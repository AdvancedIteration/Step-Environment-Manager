"""Public identity and read-only release discovery. Never downloads an update."""
import json
import re
from urllib.request import Request, urlopen
from urllib.error import HTTPError

APP_NAME = 'Step Environment Manager'
VERSION = '1.1.1'
REPOSITORY_URL = 'https://github.com/AdvancedIteration/Step-Environment-Manager'
RELEASES_URL = REPOSITORY_URL + '/releases'
LATEST_API = 'https://api.github.com/repos/AdvancedIteration/Step-Environment-Manager/releases/latest'
SUPPORT_URL = 'https://www.paypal.com/ncp/payment/BTWDTLSNDNQBG'

STRINGS = {
    'ja': {
        'support': '開発支援', 'support_hint': 'PayPalでの開発支援',
        'github_hint': 'GitHubでバージョン情報とダウンロードを開きます。',
        'check': 'ツールの更新を確認', 'checking': '最新の正式リリースを確認中…',
        'current': '最新の正式版です。', 'unpublished': '正式リリースはまだ公開されていません。',
        'available': '新しい正式版 {version} が公開されています。配布ページを開きますか？',
        'failed': '更新情報を確認できませんでした。通信状態を確認して再試行してください。',
        'installed': '使用中のバージョン', 'about': 'このツールについて',
    },
    'en': {
        'support': 'Support development', 'support_hint': 'Support development via PayPal',
        'github_hint': 'Open version information and downloads on GitHub.',
        'check': 'Check for app updates', 'checking': 'Checking the latest stable release…',
        'current': 'You have the latest stable version.', 'unpublished': 'No stable release has been published yet.',
        'available': 'Version {version} is available. Open the download page?',
        'failed': 'Could not check for updates. Check your connection and try again.',
        'installed': 'Installed version', 'about': 'About this app',
    },
    'ko': {
        'support': '개발 후원', 'support_hint': 'PayPal을 통한 개발 후원',
        'github_hint': 'GitHub에서 버전 정보와 다운로드를 엽니다.',
        'check': '도구 업데이트 확인', 'checking': '최신 정식 릴리스를 확인하는 중…',
        'current': '최신 정식 버전을 사용하고 있습니다.', 'unpublished': '아직 정식 릴리스가 게시되지 않았습니다.',
        'available': '새 버전 {version}이 있습니다. 다운로드 페이지를 여시겠습니까?',
        'failed': '업데이트 정보를 확인하지 못했습니다. 연결 상태를 확인하고 다시 시도하세요.',
        'installed': '사용 중인 버전', 'about': '앱 정보',
    },
}


def strings():
    from setup_i18n import language
    return STRINGS[language()]


def version_tuple(value):
    match = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', value)
    if not match:
        raise ValueError('Unsupported release version')
    return tuple(map(int, match.groups()))


def latest(opener=urlopen):
    """Read public GitHub metadata only; do not send local settings or credentials."""
    request = Request(LATEST_API, headers={
        'Accept': 'application/vnd.github+json', 'User-Agent': APP_NAME.replace(' ', '-') + '/' + VERSION,
        'X-GitHub-Api-Version': '2022-11-28',
    })
    try:
        with opener(request, timeout=12) as response:
            body = response.read(1024 * 1024 + 1)
    except HTTPError as error:
        if error.code == 404:
            return {'state': 'unpublished'}
        raise
    if len(body) > 1024 * 1024:
        raise ValueError('Release metadata too large')
    data = json.loads(body)
    if data.get('draft') or data.get('prerelease'):
        raise ValueError('Not a stable public release')
    tag = data['tag_name']
    remote = version_tuple(tag)
    # Construct the trusted destination instead of opening arbitrary API-supplied URLs.
    return dict(state='available' if remote > version_tuple(VERSION) else 'current',
                version=tag.removeprefix('v'), url=REPOSITORY_URL + '/releases/tag/' + tag)
