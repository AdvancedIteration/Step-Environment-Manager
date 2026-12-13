from games import game_path, describe
"""Read-only checks that supplement the integrated song inventory."""
from collections import Counter, defaultdict
from functools import cache
import hashlib
from itertools import combinations
from pathlib import Path
import re
import unicodedata

from initialize_system_settings import THEME


DANCESTAGE_VIDEO = 'DanceStage動画'
VIDEO_EXTENSIONS = ('.mp4', '.avi', '.mov', '.m2ts', '.m2v', '.wmv', '.mpg', '.mpeg')
OTHER_VIDEO_EXTENSIONS = ('.webm', '.mkv', '.flv')
DUPLICATE_CLASSES = (
    '完全一致', '片方が上位互換', '譜面差分あり', '譜面構成が違う', 'Lv違いあり',
    'タイミング違い', '音源違い', '比較未確定', '曲名のみ一致',
)
TIMING = re.compile(
    r'(?i)#(NOTEDATA|OFFSET|BPMS|STOPS|FREEZES|DELAYS|WARPS|'
    r'TIMESIGNATURES|TICKCOUNTS|COMBOS|SPEEDS|SCROLLS|FAKES|BPM|CHANGEBPM|'
    r'GAP|MUSIC|FILE|ATTACKS):([^;]*);'
)
STAGE_RULE = re.compile(r'(?m)^\s*(?:if|elseif)\s+title\s*==\s*"([^"]+)"\s+then\s+return\s+"([^"]+)"')


def metadata_key(value):
    return ' '.join(unicodedata.normalize('NFKC', value or '').casefold().split())


def display_titles(row):
    title = row['Title']
    subtitle = row.get('Subtitle') or ''
    full = f'{title} {subtitle}' if subtitle else title
    translit = row.get('TitleTranslit') or title
    translit_subtitle = row.get('SubtitleTranslit') or subtitle
    return full, f'{translit} {translit_subtitle}' if translit_subtitle else translit


class StageMovieRules(dict):
    """Movie-only lookup plus non-movie assignments needed to avoid false fallbacks."""
    def __init__(self,movies,assignments,fallback_stages=()):
        super().__init__(movies);self.assignments=assignments;self.fallback_stages=set(fallback_stages)


def stage_assignment(row,rules):
    assignments=getattr(rules,'assignments',rules)
    # Resolve against *all* stage assignments before asking if a movie is required.
    # A full remix title assigned to a normal stage must not fall through to an
    # original-song transliteration that happens to match a movie stage.
    return next((assignments[t] for t in display_titles(row) if t in assignments),None)


def stage_movie_rules(root):
    scripts = game_path(root, 'Appearance/Themes') / THEME / 'Scripts'
    try:
        manager = (scripts / '07 StagesManager.lua').read_text(encoding='utf-8-sig')
        stages = (scripts / '07 DanceStages.lua').read_text(encoding='utf-8-sig')
    except (OSError, UnicodeError):
        return {}
    patterns = re.search(r'(?m)^VIDEO_STAGE_PATTERNS\s*=\s*\{([^}]+)\}', stages)
    if not patterns:
        return {}
    video_names = tuple(re.findall(r'"([^"]+)"', patterns[1]))
    first_rules = {}
    for title, stage in STAGE_RULE.findall(manager):
        first_rules.setdefault(title, stage)
    uses_song_music = {};fallback_stages=set()
    for stage in set(first_rules.values()):
        if not any(name in stage for name in video_names):
            continue
        if Path(stage).name != stage:
            continue
        # Some video stages use built-in animations. Require a loader that looks up song music.
        for name in ('LoaderA.lua', 'LoaderB.lua'):
            try:
                code = (root / 'DanceStages' / stage / name).read_text(encoding='utf-8-sig')
            except (OSError, UnicodeError):
                continue
            if 'HasVideo()' in code and 'GetMusicPath()' in code:
                uses_song_music[stage] = True
                bundled=re.findall(r'"(Movie\d+\.mp4)"',code)
                if bundled and all((root/'DanceStages'/stage/movie).is_file() for movie in bundled):fallback_stages.add(stage)
                break
    return StageMovieRules({title: stage for title, stage in first_rules.items() if stage in uses_song_music},first_rules,fallback_stages)


def stage_movie_issue(row, rules):
    if not row.get('MusicPath') or not row.get('SimPath'):
        return None
    # The theme calls GetDisplayFullTitle; either spelling can be selected via the language option.
    stage = stage_assignment(row,rules)
    if not stage or stage not in rules.values():
        return None
    music = Path(row['MusicPath'])
    # Match Lua's GetMusicPath():sub(1, -4) exactly, including long audio extensions.
    prefix = music.name[:-3]
    try:
        files = {p.name.casefold(): p for p in music.parent.iterdir() if p.is_file()}
        if any((p := files.get((prefix + ext[1:]).casefold())) is not None and p.stat().st_size
               for ext in VIDEO_EXTENSIONS):
            return None
        directory = Path(row['Dir'])
        has_video = any(p.is_file() and p.suffix.lower() in (*VIDEO_EXTENSIONS, *OTHER_VIDEO_EXTENSIONS)
                        for p in directory.iterdir())
    except OSError:
        return None
    if not has_video and stage in getattr(rules,'fallback_stages',()):return None
    reason = '動画ファイルはありますが、音源に対応するファイル名・形式の動画が見つかりません' if has_video else '曲用の動画ファイルがありません'
    return ['注意', f'{DANCESTAGE_VIDEO}（{stage}） / {reason}']


def compare_duplicates(groups, read_simfile, progress=None):
    @cache
    def audio(path):
        try:
            with Path(path).open('rb') as stream:
                if stream.read(1):
                    stream.seek(0)
                    return hashlib.file_digest(stream, 'sha256').digest()
        except OSError:
            pass
        return None

    @cache
    def timing(path):
        try:
            text = read_simfile(Path(path).read_bytes())[0]
        except (OSError, UnicodeError):
            return None
        # Keep song-wide timing separate from chart-specific timing, in file order.
        song_timing, chart_timing = {}, []
        section = song_timing
        for tag, value in TIMING.findall(text):
            tag = tag.upper()
            value = re.sub(r'\s+', '', re.sub(r'(?m)//[^\r\n]*', '', value))
            if tag == 'NOTEDATA':
                section = {}
                chart_timing.append(section)
            elif tag not in ('MUSIC', 'FILE') or section is not song_timing:
                section[tag] = value
        return song_timing, [section for section in chart_timing if section]

    rows = {}
    for index, group in enumerate(groups, 1):
        songs = group['Songs']
        records = dict(zip((song['Dir'] for song in songs), group['Records']))
        parts = {song['Dir']: [] for song in songs}
        if progress:
            progress(dict(phase='重複曲を比較中', done=index, total=len(groups), detail=group['Title']))
        for a, b in combinations(songs, 2):
            classification, reasons = compare_pair(a, b, audio, timing)
            # The summary starts with the strongest difference. Full pair comparisons stay in details.
            for song, other in ((a, b), (b, a)):
                parts[song['Dir']].append((classification, reasons, other))
        from simfile_equivalence import compare_files
        def random_compatible(a,b):
            try:
                if audio(a.get('MusicPath')or'')==audio(b.get('MusicPath')or''):return False
                compare_files(a['SimPath'],b['SimPath']);return True
            except (ValueError,OSError,KeyError,UnicodeError):return False
        bypath={s['Dir']:s for s in songs}
        for path, comparisons in parts.items():
            if not comparisons:
                continue
            exact = [other['Dir'] for cls, _, other in comparisons if cls == '完全一致']
            best = min(comparisons, key=lambda item: DUPLICATE_CLASSES.index(item[0]))
            alternatives = [path, *exact]
            keep = bool(exact) and path == min(alternatives, key=lambda p: (-records[p], p.casefold(), p))
            notes = '\n'.join(
                f"{other['Group']} / {other['FolderName']} — {cls} / {' / '.join(reasons)}"
                for cls, reasons, other in comparisons
            )
            rows[path] = dict(classification=best[0], classes=tuple(dict.fromkeys(x[0] for x in comparisons)),
                              summaries={cls: reasons[0] for cls, reasons, _ in reversed(comparisons)},
                              notes=notes, records=records[path], keep=keep,
                              audio_pairs=[other['Dir'] for cls, _, other in comparisons if cls!='曲名のみ一致'and random_compatible(bypath[path],other)])
    return rows


def compare_pair(a, b, audio, timing):
    def aliases(song, field):
        return {value for key in (field, field + 'Translit') if (value := metadata_key(song.get(key)))}

    def charts(song):
        return Counter((c['Style'].lower(), c['Difficulty'].lower(), c['NotesHash'], str(c['Meter']))
                       for c in song['Charts'] if c['HasSteps'] and c['NotesHash'])

    def notes_by_difficulty(chart_counts):
        notes = defaultdict(Counter)
        for (style, difficulty, note_hash, _), count in chart_counts.items():
            notes[style, difficulty][note_hash] += count
        return notes

    artists = aliases(a, 'Artist'), aliases(b, 'Artist')
    subtitles = aliases(a, 'Subtitle'), aliases(b, 'Subtitle')
    identity = []
    if all(artists) and not artists[0].intersection(artists[1]):
        identity.append('アーティスト名が異なる')
    if any(subtitles) and not subtitles[0].intersection(subtitles[1]):
        identity.append('サブタイトルが異なる')
    left, right = charts(a), charts(b)
    chart_class = None
    if left and right and left != right:
        left_notes, right_notes = notes_by_difficulty(left), notes_by_difficulty(right)
        if left_notes == right_notes:
            chart_class = 'Lv違いあり'
        elif left <= right or right <= left:
            chart_class = '片方が上位互換'
        elif any(left_notes[key] != right_notes[key] for key in left_notes.keys() & right_notes.keys()):
            chart_class = '譜面差分あり'
        else:
            chart_class = '譜面構成が違う'
    sound_a, sound_b = audio(a.get('MusicPath') or ''), audio(b.get('MusicPath') or '')
    time_a, time_b = timing(a.get('SimPath') or ''), timing(b.get('SimPath') or '')
    differences = [reason for reason, found in (
        ('音源ファイルの内容が異なる', sound_a and sound_b and sound_a != sound_b),
        ('譜面のタイミング指定が異なる', time_a is not None and time_b is not None and time_a != time_b),
        (chart_class, chart_class),
    ) if found]
    if identity:
        return '曲名のみ一致', identity + differences
    if differences:
        classification = {'音源ファイルの内容が異なる': '音源違い',
                          '譜面のタイミング指定が異なる': 'タイミング違い'}.get(differences[0], chart_class)
        return classification, differences
    if not all(artists) or not left or not right or not sound_a or time_a is None or not sound_b or time_b is None:
        return '比較未確定', ['アーティスト・譜面・音源の比較に必要な情報が不足']
    if any(c.get('ChartMusic') for song in (a, b) for c in song['Charts'] if c['HasSteps']):
        return '比較未確定', ['譜面別の音源指定があります']
    return '完全一致', ['音源・譜面・タイミングが一致']
