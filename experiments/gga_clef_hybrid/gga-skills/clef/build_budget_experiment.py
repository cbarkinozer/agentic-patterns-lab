"""Freeze V3 separately; reuse the successful co-resident GPU setup."""
import ast
import json
from pathlib import Path

from clef.build_submission import build_submission

ROOT=Path(__file__).resolve().parents[1]


def embedded_files(notebook):
    for cell in notebook['cells']:
        source=''.join(cell['source'])
        if cell['cell_type']=='code' and 'HYBRID_FILES=json.loads(' in source:
            for node in ast.parse(source).body:
                if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='HYBRID_FILES' for t in node.targets):
                    return json.loads(ast.literal_eval(node.value.args[0]))
    raise ValueError('no embedded hybrid package')


def build(seconds=45,seeds=(0,1)):
    notebook=json.loads(build_submission(seconds=seconds,seeds=seeds,game_fps=20).read_text())
    files=embedded_files(notebook)
    files['clef/budgeted.py']=(ROOT/'clef/budgeted.py').read_text()
    for cell in notebook['cells']:
        source=''.join(cell['source'])
        if cell['cell_type']=='code' and 'HYBRID_FILES=json.loads(' in source:
            # Replace only the package literal; preserve GPU setup and attribution.
            tree=ast.parse(source)
            node=next(n for n in tree.body if isinstance(n,ast.Assign)
                      and any(isinstance(t,ast.Name) and t.id=='HYBRID_FILES' for t in n.targets))
            lines=source.splitlines(True)
            lines[node.lineno-1:node.end_lineno]=['HYBRID_FILES=json.loads('+repr(json.dumps(files))+')\n']
            source=''.join(lines)
        if cell['cell_type']=='code' and 'HYBRID_EXPERIMENT' in source:
            source=source.replace('    reports={}\n','''    # Validate every real supervisor protocol before spending scored episode time.
    from clef.budgeted import BudgetCoach
    for probe_variant in ('prompt','functions','budgeted'):
        probe_args=experiment.parser().parse_args([
            '--mode','hybrid','--hybrid-variant',probe_variant,'--backend','local',
            '--api-base',FLASH_URL+'/v1','--model',SERVED_MODEL_NAME,'--api-timeout','35'])
        probe_cls=BudgetCoach if probe_variant=='budgeted' else experiment.Coach
        probe=probe_cls(probe_args,'SETUP CHECK: no game is running. Return {} only; do not create a plan.',None)
        try:
            probe.call([warm_image.getvalue()],{'setup_check':True,'request':'Return {} only.'})
            print('SUPERVISOR_PROTOCOL_READY',probe_variant,flush=True)
        finally:
            probe.close()
    reports={}
''')
            source=source.replace("conditions=[('direct','clef','functions'),('prompt','hybrid','prompt'),('functions','hybrid','functions')]",
                                  "conditions=[('prompt','hybrid','prompt'),('functions','hybrid','functions'),('budgeted','hybrid','budgeted')]")
            source=source.replace("'--api-timeout','35','--max-age','20',",
                                  "'--launch-helper','off','--api-timeout','35','--max-age','20',")
            source=source.replace("hybrid-experiment.json","budget-experiment.json")
            source=source.replace("print('Actual hybrid experiment complete. Creating private submission artifact.')",
                                  "assert any(r['hybrid']['plan_version']>0 for r in reports['budgeted']), 'No budgeted plan installed'\n    print('Budget-aware experiment complete; no competition submission.')")
        cell['source']=source.splitlines(True)
    notebook['cells'][0]['source']=['# Private V3: budget-aware supervisor and CLEF player\n\n',
        'Matched prompt-only, legacy functions and budgeted functions. Two seeds, '
        '45 s per game, 20 FPS / 5 Hz. Automatic launch helpers disabled for ALL '
        'conditions. New contracts, pixel preconditions, short interruptible leases '
        'and event-driven supervisor budgets are evaluated as a bundle. '
        'This is a development experiment, not an official score.\n']
    output=ROOT/'gga-budget-experiment.ipynb'
    output.write_text(json.dumps(notebook,indent=1)+'\n')
    return output


if __name__=='__main__':
    print(build())
