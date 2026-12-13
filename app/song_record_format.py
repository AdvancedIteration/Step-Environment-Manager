"""Native chart identities, verified in ProfileImport/20261029-dev."""
import hashlib
import zlib
from material_check import engine_version

def attributes(root,kind,difficulty,chart,version=None):
    version=version or engine_version(root)
    if not version:raise ValueError('ゲームのバージョンを確認できません。')
    notes=(chart['notes'] if chart.get('_format')=='ssc' else chart['notes'].strip()).encode('utf-8')
    if version.startswith('0.4.'):
        return dict(StepsType=kind,Difficulty=difficulty,OnlineDescription=chart['description'],OnlineHash=str(min(zlib.crc32(notes)&0xffffffff,2147483647)))
    if version.startswith('0.5.'):
        return dict(StepsType='StepsType_Dance_'+kind.split('-')[1].title(),ChartType=kind.replace('-','_'),Difficulty=difficulty,MD5Hash=hashlib.md5(notes).hexdigest())
    raise ValueError(f'未検証のゲームバージョンです：{version}')
