"""Stage-video explanation and reviewed placement controls inside song details."""
from pathlib import Path
from tkinter import ttk,filedialog
import setup_i18n
import setup_messages as messagebox
import stage_movie_config as model
from library_scan import DANCESTAGE_VIDEO, stage_movie_issue, stage_movie_rules

TEXT={
 'heading':('DanceStage：ステージ内動画','DanceStage: monitor video','DanceStage: 스테이지 내부 동영상'),
 'guide':('ステージ設定が「DEFAULT」の場合、この曲では「{stage}」が使用されます。\nステージ内モニターに動画を映すには、音源と同じフォルダに「音源ファイルと同名（拡張子のみ動画形式）」の動画を配置します。※譜面のBGCHANGES（通常の背景設定）はモニターには反映されず、動画ステージ使用中は通常の曲背景も非表示になります。\n\n音源：{music}\n対応する動画名：{expected}',
           'When the stage is set to DEFAULT, this song uses "{stage}".\nTo play a video on the stage monitor, place a video file in the same folder as the audio file with the exact same base name (changing only the file extension). Note: Simfile BGCHANGES (normal background settings) are not shown on the stage monitor, and normal song backgrounds are hidden while a video stage is active.\n\nMusic: {music}\nExpected movie names: {expected}',
           '스테이지 설정이 ‘DEFAULT’인 경우 이 곡에서는 「{stage}」 스테이지가 사용됩니다.\n스테이지 내부 모니터에 동영상을 표시하려면 음원과 같은 폴더에 ‘음원 파일과 같은 이름(확장자만 동영상 형식)’의 동영상을 배치하세요. ※채보의 BGCHANGES(일반 배경 설정)는 모니터에 반영되지 않으며, 동영상 스테이지 사용 중에는 일반 곡 배경도 숨겨집니다.\n\n음원: {music}\n대응 동영상 이름: {expected}'),
 'ready':('対応する動画が配置されています。','A matching movie is present.','대응 동영상이 배치되어 있습니다.'),
 'fallback':('曲用動画は省略できます。動画がない場合はステージ同梱の動画を再生します。','A song movie is optional. The stage plays its bundled movies when no matching song movie exists.','곡 동영상은 생략할 수 있습니다. 대응 동영상이 없으면 스테이지에 포함된 동영상을 재생합니다.'),
 'not_required':('ステージ設定が「DEFAULT」の場合、この曲では「{stage}」が使用されます。このステージでは音源名に合わせた曲用動画は不要です。','When the stage is set to DEFAULT, this song uses "{stage}". This stage does not require a video file matching the audio filename.','스테이지 설정이 ‘DEFAULT’인 경우 이 곡에서는 「{stage}」 스테이지가 사용됩니다. 이 스테이지는 음원 이름에 맞춘 곡 동영상이 필요하지 않습니다.'),
 'missing':('対応する動画がありません。指定された名前で動画を配置してください。','No matching movie is present. Place a movie using an expected filename.','대응 동영상이 없습니다. 지정된 이름으로 배치하세요.'),
 'copyable':('フォルダ内の既存動画を音源ファイル名に合わせてコピー配置できます（曲フォルダ名は変更しません）。「推奨動画を配置」でコピー元と配置先を確認して適用してください（BGCHANGESの追記は不要です）。','An existing video in this folder can be copied to match the audio filename (the song folder will not be renamed). Click “Place recommended movie” to review the paths and apply. No BGCHANGES edits are needed.','폴더 내 기존 동영상을 음원 파일명에 맞춰 복사 배치할 수 있습니다(곡 폴더명은 변경하지 않습니다). ‘권장 동영상 배치’에서 원본과 배치 위치를 확인한 뒤 적용하세요(BGCHANGES 추가는 필요 없습니다).'),
 'occupied':('配置先に同名ファイルがすでに存在するため、自動では上書きしません。','A file already exists at the destination and will not be overwritten.','같은 이름의 파일이 있어 자동으로 덮어쓰지 않습니다.'),
 'ambiguous':('内容の異なるコピー元動画が複数見つかりました。自動配置は行わないため、コピー元を確認して手動で選択してください。','Multiple candidate videos with different contents were found. Verify them and select a video manually.','서로 다른 원본 동영상이 여러 개 있습니다. 자동 배치하지 않으므로 원본을 확인하세요.'),
 'source_missing':('Songsおよび追加曲フォルダ内から通常版の動画が見つかりませんでした（グループ名を問わず検索済み）。「動画を選んで配置…」からコピー元を手動で指定することもできます。',"Could not find the original song's video in Songs or additional song folders (searched across all group names). Click “Choose movie…” to select a video file manually.",'Songs 및 추가 곡 폴더에서 원곡 동영상을 찾지 못했습니다(모든 그룹 검색 완료). ‘동영상 선택…’에서 원본 파일을 직접 지정할 수도 있습니다.'),
 'source':('コピー元：','Source: ','원본: '),'target':('配置先：','Destination: ','대상: '),
 'apply':('推奨動画を配置','Place recommended movie','권장 동영상 배치'),
 'choose':('動画を選んで配置…','Choose movie…','동영상 선택…'),
 'restore':('動画の配置を元に戻す','Undo movie placement','동영상 배치 되돌리기'),
 'confirm':('動画を配置しますか？','Place this movie?','동영상을 배치할까요?'),
 'confirm_restore':('このツールで配置した動画を取り除き、配置前へ戻します。コピー元や譜面、スコアは変更しません。','Remove the movie placed by this tool. The original source, charts and scores are preserved.','이 도구로 배치한 동영상을 제거합니다. 원본, 채보, 점수는 변경하지 않습니다.'),
 'note':('コピー元の動画はそのまま残ります（譜面・BGCHANGES・セーブデータは変更しません）。ゲームを終了してから実行してください。','The source is preserved. Charts, BGCHANGES and save data are unchanged. Close the game before applying.','원본은 남겨 둡니다. 채보, BGCHANGES, 세이브 데이터는 변경하지 않습니다. 게임을 종료한 뒤 실행하세요.'),
 'error':('動画の構成を確認してください','Check the movie configuration','동영상 구성을 확인하세요'),
}
def tr(key):return TEXT[key][{'ja':0,'en':1,'ko':2}.get(setup_i18n.language(),1)]

def attach_controls(app,row,window,footer,body,on_changed):
    root=Path(app.path.get()).resolve()
    try:info=model.inspect(root,row)
    except (OSError,ValueError):return
    if not info:return
    base=body.get('1.0','end-1c')
    apply_button=ttk.Button(footer,text=tr('apply'))
    restore_button=ttk.Button(footer,text=tr('restore'))
    apply_button.pack(side='left',padx=6);restore_button.pack(side='left')
    choose_button=ttk.Button(footer,text=tr('choose'));choose_button.pack(side='left',padx=6)
    timers=set()
    def later(fn):
        token=None
        def run():timers.discard(token);fn()
        token=window.after(100,run);timers.add(token)
    def cleanup(event):
        if event.widget is window:
            for token in timers:window.after_cancel(token)
            timers.clear()
    window.bind('<Destroy>',cleanup,add='+')
    def refresh():
        if not window.winfo_exists():return
        current=model.inspect(root,row)
        if not current:return
        if current['status']=='not_required':lines=[tr('heading'),tr('not_required').format(stage=current['stage'])]
        else:lines=[tr('heading'),tr('guide').format(stage=current['stage'],music=Path(current['music']).name,expected=' / '.join(Path(p).name for p in current['expected'])),tr(current['status'])]
        if current['source']:lines.append(tr('source')+str(Path(current['source']).parent.name)+' / '+Path(current['source']).name)
        if current['target']:lines.append(tr('target')+Path(current['target']).name)
        lines.append(tr('note'))
        body.configure(state='normal');body.delete('1.0','end');body.insert('1.0',base+'\n\n'+'\n\n'.join(lines));body.configure(state='disabled')
        enabled=current['status']=='copyable' and not app.busy
        apply_button.configure(state='normal' if enabled else 'disabled',style='Accent.TButton' if enabled else 'TButton')
        restore_button.configure(state='normal' if model.previous(root,row) and not app.busy else 'disabled')
        choose_button.configure(state='normal' if current['status'] not in ('ready','not_required','occupied') and not app.busy else 'disabled')
    def completed(_):
        row['Issues']=[i for i in (row.get('Issues')or[]) if DANCESTAGE_VIDEO not in str(i[1])]
        issue=stage_movie_issue(row,stage_movie_rules(root))
        if issue:row['Issues'].append(issue)
        refresh();on_changed()
    def check_idle():
        if not window.winfo_exists():return
        if app.busy:later(check_idle)
        else:refresh()
    def execute(fn):
        if app.busy:return
        apply_button.configure(state='disabled');restore_button.configure(state='disabled')
        app.work(fn,completed);later(check_idle)
    def proposed(proposal):
        if not window.winfo_exists():return
        text=tr('source')+proposal['source']+'\n'+tr('target')+proposal['target']+'\n\n'+tr('note')
        if messagebox.askokcancel(tr('confirm'),text,parent=window):execute(lambda:model.apply(proposal))
    def apply():
        if app.busy:return
        apply_button.configure(state='disabled');restore_button.configure(state='disabled')
        app.work(lambda:model.plan(root,row),proposed)
        later(check_idle)
    def restore():
        if app.busy:return
        folder=model.previous(root,row)
        if folder and messagebox.askokcancel(tr('restore'),tr('confirm_restore'),parent=window):execute(lambda:model.restore(folder))
    def choose():
        if app.busy:return
        source=filedialog.askopenfilename(parent=window,initialdir=row['Dir'],filetypes=[('Movie','*.mp4 *.avi *.mov *.m2ts *.m2v *.wmv *.mpg *.mpeg')])
        if source:app.work(lambda:model.plan(root,row,source),proposed)
    choose_button.configure(command=choose)
    apply_button.configure(command=apply);restore_button.configure(command=restore)
    refresh()
