"""Build a reviewed single-controller configuration without replacing live settings."""
import argparse
import copy
import json
from pathlib import Path
from controller_config import validate_buttons

def create(data,physical,side):
    if physical not in ('P1','P2') or side not in ('P1','P2'):
        raise ValueError('Select P1 or P2 for the physical source and logical play side')
    if data.get('schema_version')!=1:raise ValueError('Unsupported configuration version')
    identity=data.get('controllers',{}).get(physical)
    layout=data.get('button_layouts',{}).get(physical)
    if not identity or not layout or layout.get('controller','').upper()!=identity.upper():
        raise ValueError('A verified identity and button layout are required for the selected physical unit')
    validate_buttons(layout.get('buttons',{}))
    output=copy.deepcopy(data)
    output['active_sides']=[side]
    output['controllers']={side:identity}
    output['button_layouts']={side:copy.deepcopy(layout)}
    return output

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--physical',choices=('P1','P2'),required=True)
    parser.add_argument('--side',choices=('P1','P2'),required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    content=create(json.loads(args.source.read_text(encoding='utf-8-sig')),args.physical,args.side)
    with args.output.open('x',encoding='utf-8',newline='\n') as file:
        file.write(json.dumps(content,ensure_ascii=False,indent=2)+'\n')
    print('Created an inactive configuration proposal. Live settings were not changed: '+str(args.output))
