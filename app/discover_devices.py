"""Read-only candidates for a future physical-controller registration dialog."""
import argparse
import json
from pathlib import Path
import re
from directinput_inventory import inventory
from controller_config import ancestor_ids,load_anchors

def discover(config=None):
    try: anchors=load_anchors(config);config_error=None
    except (ValueError,RuntimeError,OSError) as exc:anchors={};config_error=str(exc)
    result={}
    for device in inventory():
        if device['name']=='vJoy Device':continue
        identities=[s for s in ancestor_ids(device['path'])
                    if re.match(r'^USB\\VID_[0-9A-F]{4}&PID_[0-9A-F]{4}',s,re.I)
                    and '&MI_' not in s.split('\\')[1].upper()]
        if not identities:continue
        instance=identities[0];key=instance.upper()
        if key not in result:
            side=next((side for side,value in anchors.items() if value.upper()==key),None)
            result[key]={'name':device['name'],'instance_id':instance,'registered_side':side,
                         'b2l_named':'b2l' in device['name'].lower(),'interfaces':[]}
        result[key]['interfaces'].append({'joy':device['joy'],'path':device['path'],
                                          'instance_guid':device['instance_guid'],'buttons':device['buttons']})
    return {'read_only':True,'config_error':config_error,'candidates':list(result.values()),
            'note':'表示名やJoy番号だけでは、左右（1P／2P）やボタン配列の互換性を自動判別できません。'}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path);args=parser.parse_args()
    text=json.dumps(discover(),ensure_ascii=False,indent=2)+'\n'
    if args.output:args.output.write_text(text,encoding='utf-8')
    print(text)
