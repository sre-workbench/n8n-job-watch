#!/usr/bin/env python3
"""Build the two n8n workflow files from src/ and a settings file.

  python3 build.py                              -> workflows/ from settings.example.json
  python3 build.py --settings settings.json --out build   -> your own version (both ignored by git)
  python3 build.py --check                      -> fail if workflows/ is not up to date (used in CI)
"""
import argparse, json, pathlib, re, sys

HERE = pathlib.Path(__file__).parent
ap = argparse.ArgumentParser()
ap.add_argument('--settings', default=str(HERE / 'settings.example.json'))
ap.add_argument('--out', default=str(HERE / 'workflows'))
ap.add_argument('--check', action='store_true')
args = ap.parse_args()

rd = lambda f: (HERE / 'src' / f).read_text(encoding='utf-8')
LIB = rd('lib.js')
cfg = json.loads(pathlib.Path(args.settings).read_text(encoding='utf-8'))
MAIN, SUB, CRED = 'jobwatchMain0001', 'jobwatchSource01', 'jobwatchNtfy0001'

def node(name, typ, ver, params, x, y, **kw):
    return dict(id='jw-' + re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-'), name=name, type='n8n-nodes-base.' + typ, typeVersion=ver, position=[x, y], parameters=params, **kw)
code = lambda name, js, x, y, **kw: node(name, 'code', 2, {'jsCode': js}, x, y, **kw)
def iff(name, expr, x, y):
    return node(name, 'if', 2.2, {'conditions': {'options': {'caseSensitive': True, 'leftValue': '', 'typeValidation': 'strict', 'version': 2}, 'combinator': 'and',
        'conditions': [{'id': 'c1', 'leftValue': expr, 'rightValue': '', 'operator': {'type': 'boolean', 'operation': 'true', 'singleValue': True}}]}, 'options': {}}, x, y)
TBL = {'__rl': True, 'mode': 'name', 'value': 'job_watch_results'}
COLS = [('job_id','string'),('title','string'),('company','string'),('loc','string'),('url','string'),('score','number'),('model_score','number'),('floored','boolean'),('decision','string'),('reason','string')]
def ntfy(name, body, x, y, **kw):
    return node(name, 'httpRequest', 4.2, {'method': 'POST', 'url': "={{ $('Settings').first().json.ntfy_server }}", 'authentication': 'genericCredentialType', 'genericAuthType': 'httpHeaderAuth',
        'sendBody': True, 'specifyBody': 'json', 'jsonBody': body, 'options': {'timeout': 20000}}, x, y, credentials={'httpHeaderAuth': {'id': CRED, 'name': 'ntfy job-leads (write-only)'}}, **kw)
def link(pairs):
    c = {}
    for a, o, b in pairs:
        m = c.setdefault(a, {'main': []})['main']
        while len(m) <= o: m.append([])
        m[o].append({'node': b, 'type': 'main', 'index': 0})
    return c
sub = dict(id=SUB, name='job-watch: read one source', active=False, settings={'executionOrder': 'v1', 'saveDataSuccessExecution': 'none', 'saveManualExecutions': False, 'callerPolicy': 'workflowsFromSameOwner'},
  nodes=[node('One source', 'executeWorkflowTrigger', 1.1, {'inputSource': 'passthrough'}, 0, 0),
    node('Get jobs', 'httpRequest', 4.2, {'url': '={{ $json.url }}', 'sendHeaders': True, 'headerParameters': {'parameters': [{'name': 'User-Agent', 'value': 'job-watch'}]},
        'options': {'timeout': 40000, 'response': {'response': {'fullResponse': True, 'responseFormat': 'json'}}}}, 220, 0, onError='continueRegularOutput', retryOnFail=True, maxTries=2, waitBetweenTries=3000),
    code('Normalise and filter', rd('normalise.js').replace('__LIB__', LIB), 440, 0)],
  connections=link([('One source',0,'Get jobs'),('Get jobs',0,'Normalise and filter')]), pinData={})
main = dict(id=MAIN, name='job-watch', active=False, settings={'executionOrder': 'v1', 'timezone': 'Europe/Amsterdam', 'saveDataSuccessExecution': 'all'}, pinData={},
  nodes=[node('Every day 07:30', 'scheduleTrigger', 1.2, {'rule': {'interval': [{'field': 'cronExpression', 'expression': '30 7 * * *'}]}}, 0, -100),
    node('Run by hand', 'manualTrigger', 1, {}, 0, 100),
    code('Settings', rd('settings.js').replace('__CFG__', json.dumps(cfg, indent=2, ensure_ascii=False)), 220, 0),
    node('Create results table once', 'dataTable', 1, {'resource': 'table', 'operation': 'create', 'tableName': 'job_watch_results', 'columns': {'column': [{'name': n, 'type': t} for n, t in COLS]}, 'options': {'createIfNotExists': True}}, 440, 0),
    node('Jobs handled before', 'dataTable', 1, {'resource': 'row', 'operation': 'get', 'dataTableId': TBL, 'matchType': 'allConditions', 'filters': {}, 'returnAll': True}, 660, 0, alwaysOutputData=True),
    code('List sources', rd('sources.js'), 880, 0),
    node('Read one source', 'executeWorkflow', 1.2, {'source': 'database', 'workflowId': {'__rl': True, 'mode': 'id', 'value': SUB}, 'workflowInputs': {'mappingMode': 'defineBelow', 'value': {}}, 'mode': 'each', 'options': {'waitForSubWorkflow': True}}, 1100, 0),
    code('Pick new jobs', rd('picknew.js'), 1320, 0),
    iff('Any new jobs?', "={{ $json.type === 'job' }}", 1540, 0),
    node('Score one job at a time', 'splitInBatches', 3, {'options': {}}, 1760, -100),
    node('Score with local model', 'httpRequest', 4.2, {'method': 'POST', 'url': "={{ $('Settings').first().json.ollama_url }}", 'sendBody': True, 'specifyBody': 'json',
        'jsonBody': "={{ JSON.stringify({ model: $('Settings').first().json.model, prompt: $json.prompt, stream: false, format: 'json', options: { temperature: 0, num_ctx: 4096 } }) }}",
        'options': {'timeout': 300000, 'response': {'response': {'responseFormat': 'json'}}}}, 1980, 60, onError='continueRegularOutput'),
    code('Decide', rd('decide.js').replace('__LIB__', LIB), 2200, -100),
    node('One job at a time', 'splitInBatches', 3, {'options': {}}, 2420, -100),
    iff('Send alert?', "={{ $json.decision === 'send' }}", 2640, -20),
    ntfy('Send to ntfy', "={{ JSON.stringify({ topic: $('Settings').first().json.ntfy_topic, title: `${$json.score}: ${$json.title} @ ${$json.company}`, message: `${$json.loc}\\n${$json.reason}\\n${$json.url}`, click: $json.url, tags: ['briefcase'] }) }}", 2860, -120, onError='continueErrorOutput'),
    node('Note failed send', 'noOp', 1, {}, 3080, -20),
    iff('Finished with this job?', "={{ ['low', 'shadow'].includes($json.decision) }}", 2860, 140),
    node('Save result', 'dataTable', 1, {'resource': 'row', 'operation': 'upsert', 'dataTableId': TBL, 'matchType': 'allConditions', 'filters': {'conditions': [{'keyName': 'job_id', 'condition': 'eq', 'keyValue': "={{ $('One job at a time').item.json.id }}"}]},
        'columns': {'mappingMode': 'defineBelow', 'matchingColumns': [], 'schema': [{'id': n, 'displayName': n, 'required': False, 'defaultMatch': False, 'display': True, 'type': t, 'canBeUsedToMatch': True} for n, t in COLS],
            'value': {n: "={{ $('One job at a time').item.json.%s }}" % ('id' if n == 'job_id' else n) for n, _ in COLS}}, 'options': {}}, 3300, 0),
    code('Daily summary', rd('summary.js'), 2640, -300),
    iff('Live mode?', '={{ $json.live }}', 2860, -300),
    ntfy('Send summary', "={{ JSON.stringify({ topic: $('Settings').first().json.ntfy_topic, title: $json.title, message: $json.body, priority: $json.priority, tags: $json.tags }) }}", 3080, -320)],
  connections=link([('Every day 07:30',0,'Settings'),('Run by hand',0,'Settings'),('Settings',0,'Create results table once'),('Create results table once',0,'Jobs handled before'),('Jobs handled before',0,'List sources'),
    ('List sources',0,'Read one source'),('Read one source',0,'Pick new jobs'),('Pick new jobs',0,'Any new jobs?'),('Any new jobs?',0,'Score one job at a time'),('Score one job at a time',1,'Score with local model'),('Score with local model',0,'Score one job at a time'),('Score one job at a time',0,'Decide'),('Any new jobs?',1,'Daily summary'),
    ('Decide',0,'One job at a time'),('One job at a time',0,'Daily summary'),('One job at a time',1,'Send alert?'),('Send alert?',0,'Send to ntfy'),('Send alert?',1,'Finished with this job?'),
    ('Send to ntfy',0,'Save result'),('Send to ntfy',1,'Note failed send'),('Note failed send',0,'One job at a time'),('Finished with this job?',0,'Save result'),('Finished with this job?',1,'One job at a time'),
    ('Save result',0,'One job at a time'),('Daily summary',0,'Live mode?'),('Live mode?',0,'Send summary')]))

bad = 0
for name, wf in (('read-one-source.json', sub), ('job-watch.json', main)):
    text = json.dumps(wf, indent=2, ensure_ascii=False) + '\n'
    f = pathlib.Path(args.out) / name
    if args.check:
        ok = f.exists() and f.read_text(encoding='utf-8') == text
        bad += not ok
        print('up to date' if ok else 'OUT OF DATE, run build.py', name)
    else:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding='utf-8')
        print('wrote', f)
sys.exit(bool(bad))
