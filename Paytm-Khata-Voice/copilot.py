"""Khata Agent: an AI agent that works the whole khata for the owner.

Goal -> the model plans and calls tools (several steps, several calls per
step) -> it proposes actions with reasons -> a policy layer in code checks
every proposal (and tells the model why if it refuses, so it can fix it) ->
proposals wait in the owner's inbox -> the owner approves -> the action runs
and the outcome is remembered for next time.

The model never writes to the ledger. It can only read, propose and take
notes. If the AI is unavailable, a rule-based planner fills the inbox so the
shop keeps working ("basic mode").
"""
import asyncio, json, os, re, secrets, time

import httpx

from ledger import Ledger, money, DAY
from i18n import norm_lang, reminder_msg, collections_brief
from agent import latin_name

KEY = os.getenv('GEMINI_API_KEY', '')
# Best first; if a model is overloaded or slow, the agent moves to the next one.
MODELS = [m.strip() for m in os.getenv('AGENT_MODELS', 'gemini-3.5-flash,gemini-3.5-flash-lite,gemini-3.1-flash-lite').split(',') if m.strip()]
CALL_TIMEOUT_S = 12
_BUSY_UNTIL: dict[str, float] = {}   # model -> time it may be tried again
BUSY_FOR_S = 300


def _healthy_models():
    now = time.time()
    ok = [m for m in MODELS if _BUSY_UNTIL.get(m, 0) < now]
    return ok or list(MODELS[-1:])
MAX_STEPS = 8
DEADLINE_S = 40

ACTIONS_TABLE = """CREATE TABLE IF NOT EXISTS agent_actions(
    id TEXT PRIMARY KEY, run_id TEXT, kind TEXT, customer_id INTEGER, payload TEXT,
    reason TEXT, status TEXT, created_at DOUBLE PRECISION, decided_at DOUBLE PRECISION)"""
RUNS_TABLE = """CREATE TABLE IF NOT EXISTS agent_runs(
    id TEXT PRIMARY KEY, goal TEXT, mode TEXT, lang TEXT, summary TEXT, trace TEXT, created_at DOUBLE PRECISION)"""

LANG_NAME = {'en': 'English', 'hi': 'Hindi (Devanagari script)', 'te': 'Telugu (Telugu script)'}

SYSTEM = """You are the Khata Agent for a small Indian kirana shop. You work for the shop owner.
Your job: look after the shop's credit book (khata) so the owner gets paid back, gives credit wisely and keeps good relations with customers.

How to work:
- Investigate with tools before deciding. Look at each customer's profile before proposing anything about them.
- Use several tool calls per step when useful.
- Propose concrete actions with a short, specific reason based on the facts you saw (amounts, days, payment habits, notes).
- Respect customers: be polite, never threatening. Customers with a dispute need the dispute sorted out, not a reminder.
- Write each reminder in the CUSTOMER's language (en, hi or te) using that script. Use their first name, the exact amount due as shown by tools (for example "₹2,475"), and the shop name. One or two short sentences.
- Use remember() to save a useful observation about a customer's habits for next time.
- You cannot change the ledger. The owner approves every action.
- If a tool refuses a proposal, read the reason and fix it or move on.
- When done, call finish() with a short briefing for the owner in {owner_lang}: what matters today and what you SUGGEST. Max 3 sentences, plain words, no jargon.
- Be truthful: nothing is sent, paused or changed until the owner approves. Say "I suggest…" or "ready for your approval"; never say a reminder was sent or credit was stopped."""

TOOL_SPECS = [
    ('shop_overview', 'Totals for the shop: amount owed, customers, credit check counts, reminders sent recently and money collected after them.', {}),
    ('list_customers', 'Every customer with amount due, oldest unpaid days, days since last payment and credit check label.', {}),
    ('customer_profile', 'Full picture of one customer: balance, payment habits, recent entries, disputes, consent, reminder history and your saved notes.', {'customer_id': 'integer'}),
    ('reminder_rules', 'Which customers may receive a reminder today and why others may not (consent, STOP, dispute, reminded recently, not due).', {}),
    ('propose_reminder', 'Propose a payment reminder for the owner to approve. Message must be in the customer language with their first name and exact due amount.',
     {'customer_id': 'integer', 'message': 'string', 'tone': 'string:gentle|due|firm', 'reason': 'string'}),
    ('propose_credit_limit', 'Propose a maximum new credit for a customer (0 means pause credit). Reason must cite their payment facts.',
     {'customer_id': 'integer', 'limit_rupees': 'number', 'reason': 'string'}),
    ('propose_dispute_followup', 'Ask the owner to sort out an open dispute with a customer, with a suggestion.',
     {'customer_id': 'integer', 'suggestion': 'string'}),
    ('remember', 'Save a short observation about a customer for future runs.', {'customer_id': 'integer', 'note': 'string'}),
    ('finish', 'End the run with a briefing for the owner.', {'briefing': 'string'}),
]
ASK_TOOLS = {'shop_overview', 'list_customers', 'customer_profile', 'reminder_rules', 'finish'}


def _declarations(allowed=None):
    out = []
    for name, desc, params in TOOL_SPECS:
        if allowed and name not in allowed:
            continue
        props, req = {}, []
        for p, t in params.items():
            if t.startswith('string:'):
                props[p] = {'type': 'string', 'enum': t.split(':', 1)[1].split('|')}
            else:
                props[p] = {'type': t}
            req.append(p)
        out.append({'name': name, 'description': desc, 'parameters': {'type': 'object', 'properties': props, 'required': req}})
    return out


def _paise(s: str) -> int:
    return int(round(float(str(s).replace('₹', '').replace(',', '') or 0) * 100))


class KhataAgent:
    def __init__(self, ledger: Ledger, lang='en', http: httpx.AsyncClient | None = None):
        self.l = ledger
        self.lang = norm_lang(lang)
        self.http = http
        self.run_id = secrets.token_urlsafe(8)
        self.trace: list[dict] = []
        self.proposals: list[dict] = []
        self.briefing = ''
        self.mode = 'ai'
        self.model_used = None

    # ---- read tools ------------------------------------------------------
    def _customers(self):
        return {c['id']: dict(c) for c in self.l.db.execute('SELECT id,name,lang,phone,consent FROM customers').fetchall()}

    def t_shop_overview(self):
        cs = self._customers()
        scores = [self.l.score(cid) for cid in cs]
        owed = sum(_paise(s['facts']['outstanding']) for s in scores)
        labels = {}
        for s in scores:
            labels[s['label']] = labels.get(s['label'], 0) + 1
        week = time.time() - 7 * DAY
        rows = self.l.db.execute("SELECT type,amount FROM book WHERE created_at>? AND status NOT IN ('VOID','SUPERSEDED','DISPUTED')", (week,)).fetchall()
        paid = sum(r[1] for r in rows if r[0] == 'payment'); given = sum(r[1] for r in rows if r[0] == 'credit')
        disputed = sum(x['amount'] * (1 if x['type'] == 'credit' else -1)
                       for cid in cs for x in self.l.entries(cid) if x['status'] == 'DISPUTED')
        return dict(shop=self.l.shop, customers=len(cs), total_owed=money(owed + max(0, disputed)),
                    of_which_disputed=money(max(0, disputed)), credit_check=labels,
                    this_week=dict(payments_received=money(paid), credit_given=money(given)),
                    after_reminders_last_7_days=self.l.collections_report(), today=time.strftime('%Y-%m-%d'))

    def t_list_customers(self):
        out = []
        for cid, c in self._customers().items():
            s = self.l.score(cid); f = s['facts']
            out.append(dict(customer_id=cid, name=c['name'], language=c['lang'], due=f['outstanding'],
                            oldest_unpaid_days=f['oldest_unpaid_days'], last_payment_days=f['last_payment_days'],
                            credit_check=s['label']))
        return dict(customers=sorted(out, key=lambda x: -_paise(x['due'])))

    def t_customer_profile(self, customer_id):
        cid = int(customer_id)
        c = self._customers().get(cid)
        if not c:
            return dict(error='No such customer.')
        s = self.l.score(cid); f = s['facts']
        rows = self.l.entries(cid)
        recent = [dict(type=x['type'], amount=money(x['amount']), days_ago=int((time.time() - x['created_at']) / DAY), status=x['status'])
                  for x in rows[-8:]]
        rem = self.l.db.execute("SELECT ts FROM audit WHERE customer_id=? AND event='REMINDER_SENT' ORDER BY ts DESC", (cid,)).fetchall()
        notes = [r[0] for r in self.l.db.execute("SELECT detail FROM audit WHERE customer_id=? AND event='AGENT_NOTE' ORDER BY ts DESC", (cid,)).fetchall()][:5]
        limit = self.l.db.execute("SELECT detail FROM audit WHERE customer_id=? AND event='CREDIT_LIMIT' ORDER BY ts DESC", (cid,)).fetchone()
        consent = {1: 'agreed', -1: 'said STOP'}.get(c['consent'], 'not agreed')
        return dict(customer_id=cid, name=c['name'], language=c['lang'], consent=consent, has_phone=bool(c['phone']),
                    due=f['outstanding'], oldest_unpaid_days=f['oldest_unpaid_days'], last_payment_days=f['last_payment_days'],
                    late_payments=f['late_count'], repaid_pct_recent=f['repaid_pct'], credit_check=s['label'],
                    typical_monthly_room=s['room'], open_disputes=s['disputes'], recent_entries=recent,
                    reminders_sent=[int((time.time() - r[0]) / DAY) for r in rem][:5], reminders_days_ago_note='days ago',
                    credit_limit=json.loads(limit[0]) if limit else None, your_notes=notes)

    def t_reminder_rules(self):
        p = self.l.collections_plan()
        return dict(may_remind=[dict(customer_id=x['customer_id'], name=x['name'], due=x['due'], language=x['lang'], suggested_tone=x['tone'],
                                     ignored_reminders=x['ignored']) for x in p['plan']],
                    may_not=[dict(customer_id=x['customer_id'], name=x['name'], why=x['why']) for x in p['skipped']])

    # ---- propose tools (policy checked) ---------------------------------
    def _propose(self, kind, cid, payload, reason):
        if any(p['kind'] == kind and p['customer_id'] == cid for p in self.proposals):
            return dict(refused='Already proposed this for this customer.')
        self.proposals.append(dict(id=secrets.token_urlsafe(8), kind=kind, customer_id=cid, payload=payload, reason=str(reason)[:300]))
        return dict(ok=True, queued_for_owner=True)

    def t_propose_reminder(self, customer_id, message, tone, reason):
        cid = int(customer_id)
        plan = {x['customer_id']: x for x in self.l.collections_plan()['plan']}
        skipped = {x['customer_id']: x['why'] for x in self.l.collections_plan()['skipped']}
        if cid not in plan:
            return dict(refused=f"Not allowed to remind this customer today: {skipped.get(cid, 'nothing due')}.")
        x = plan[cid]
        msg = ' '.join(str(message).split())
        first = x['name'].split()[0]
        # Guardrails: exact amount, right person, no other money figures, sane length.
        if x['due'] not in msg:
            return dict(refused=f"Message must contain the exact due amount {x['due']}.")
        if first.lower() not in msg.lower() and first.lower() not in latin_name(msg):
            return dict(refused=f"Message must address the customer by first name {first}.")
        others = set(re.findall(r'₹\s?[\d,]+(?:\.\d+)?', msg)) - {x['due']}
        if others:
            return dict(refused=f"Message mentions other amounts {sorted(others)}; only {x['due']} is allowed.")
        if len(msg) > 420:
            return dict(refused='Message too long; keep it to two short sentences.')
        if re.search(r'police|court|legal action|shame|पुलिस|కోర్టు|పోలీస్', msg, re.I):
            return dict(refused='Message must stay polite and non-threatening.')
        return self._propose('reminder', cid, dict(name=x['name'], due=x['due'], due_paise=x['due_paise'], lang=x['lang'],
                                                   tone=tone if tone in ('gentle', 'due', 'firm') else x['tone'], message=msg), reason)

    def t_propose_credit_limit(self, customer_id, limit_rupees, reason):
        cid = int(customer_id)
        c = self._customers().get(cid)
        if not c:
            return dict(refused='No such customer.')
        lim = float(limit_rupees)
        if lim < 0 or lim > 50000:
            return dict(refused='Limit must be between ₹0 and ₹50,000.')
        if not re.search(r'\d', str(reason)):
            return dict(refused='Reason must cite payment facts with numbers (days, amounts or counts).')
        return self._propose('credit_limit', cid, dict(name=c['name'], limit=money(int(lim * 100)), limit_paise=int(lim * 100)), reason)

    def t_propose_dispute_followup(self, customer_id, suggestion):
        cid = int(customer_id)
        if not self.l.score(cid)['disputes']:
            return dict(refused='This customer has no open dispute.')
        c = self._customers()[cid]
        return self._propose('dispute', cid, dict(name=c['name'], suggestion=str(suggestion)[:300]), suggestion)

    def t_remember(self, customer_id, note):
        cid = int(customer_id)
        if cid not in self._customers():
            return dict(refused='No such customer.')
        self.l.event('agent', 'AGENT_NOTE', cid, detail=str(note)[:200])
        return dict(ok=True)

    # ---- loop -------------------------------------------------------------
    def _run_tool(self, name, args, allowed):
        if name not in allowed or not hasattr(self, 't_' + name):
            return dict(refused=f'Tool {name} is not available.')
        try:
            return getattr(self, 't_' + name)(**args)
        except (TypeError, ValueError, KeyError) as e:
            return dict(error=f'Bad arguments: {e}')

    async def _loop(self, goal, allowed):
        system = SYSTEM.replace('{owner_lang}', LANG_NAME[self.lang])
        contents = [dict(role='user', parts=[dict(text=goal)])]
        decl = _declarations(allowed)
        deadline = time.monotonic() + DEADLINE_S
        http = self.http or httpx.AsyncClient(timeout=CALL_TIMEOUT_S)
        models = _healthy_models()
        try:
            for step in range(MAX_STEPS):
                if time.monotonic() > deadline:
                    break
                payload = dict(systemInstruction=dict(parts=[dict(text=system)]), contents=contents,
                               tools=[dict(functionDeclarations=decl)],
                               toolConfig=dict(functionCallingConfig=dict(mode='ANY')),
                               generationConfig=dict(temperature=0.3))
                res = None
                while models:
                    url = f'https://generativelanguage.googleapis.com/v1beta/models/{models[0]}:generateContent'
                    try:
                        res = await http.post(url, headers={'x-goog-api-key': KEY}, json=payload)
                    except httpx.TimeoutException:
                        res = None
                    if res is not None and res.status_code == 200:
                        break
                    _BUSY_UNTIL[models.pop(0)] = time.time() + BUSY_FOR_S   # busy or slow: skip it for a while
                if res is None or res.status_code != 200:
                    raise httpx.HTTPError('No model available')
                self.model_used = url.split('/models/')[1].split(':')[0]
                model = res.json()['candidates'][0]['content']
                calls = [p['functionCall'] for p in model.get('parts', []) if 'functionCall' in p]
                if not calls:
                    break
                contents.append(model)
                responses = []
                for call in calls:
                    name, args = call['name'], call.get('args', {}) or {}
                    if name == 'finish':
                        self.briefing = str(args.get('briefing', '')).strip()
                        self.trace.append(dict(step=step + 1, tool='finish', args={}, result='done'))
                        return True
                    out = self._run_tool(name, args, allowed)
                    self.trace.append(dict(step=step + 1, tool=name, args={k: v for k, v in args.items() if k != 'message'},
                                           result=_short(out)))
                    responses.append(dict(functionResponse=dict(name=name, response=out)))
                contents.append(dict(role='user', parts=responses))
            return bool(self.trace)
        finally:
            if not self.http:
                await http.aclose()

    # ---- public -----------------------------------------------------------
    async def review(self):
        """Daily review: investigate the khata and fill the owner's inbox."""
        goal = ('Do the daily khata review. Check the overview and reminder rules, look at the customers who matter most, '
                'then propose reminders, credit limits for risky customers and dispute follow-ups. Save notes about habits you notice. '
                'Finish with a briefing.')
        ok = False
        if KEY:
            try:
                ok = await self._loop(goal, {n for n, _, _ in TOOL_SPECS})
            except (httpx.HTTPError, KeyError, IndexError, ValueError):
                ok = False
        if not ok or not self.briefing:
            self._basic_review()
        return self._save('review')

    async def ask(self, question):
        """Answer any question about the shop using read-only tools."""
        goal = f'The owner asks: "{question}". Investigate with tools and answer in finish(briefing=...) in {LANG_NAME[self.lang]}, in 1-3 short sentences with exact numbers and names.'
        ok = False
        if KEY:
            try:
                ok = await self._loop(goal, ASK_TOOLS)
            except (httpx.HTTPError, KeyError, IndexError, ValueError):
                ok = False
        if not ok or not self.briefing:
            self.mode = 'basic'
            o = self.t_shop_overview()
            self.briefing = {'en': f"Customers owe {o['total_owed']} in total.", 'hi': f"ग्राहकों पर कुल {o['total_owed']} बाकी है।",
                             'te': f"కస్టమర్ల మొత్తం బాకీ {o['total_owed']}."}[self.lang]
        return dict(answer=self.briefing, mode=self.mode if self.mode == 'basic' else f'ai:{self.model_used}', trace=self.trace)

    def _basic_review(self):
        """Rule-based fallback so the inbox works without AI."""
        self.mode = 'basic'
        self.proposals = []
        p = self.l.collections_plan()
        for x in p['plan']:
            msg = reminder_msg(x['name'], self.l.shop, x['due'], x['oldest_days'], x['tone'], x['lang'])
            self.proposals.append(dict(id=secrets.token_urlsafe(8), kind='reminder', customer_id=x['customer_id'],
                                       payload=dict(name=x['name'], due=x['due'], due_paise=x['due_paise'], lang=x['lang'], tone=x['tone'], message=msg),
                                       reason=f"{x['due']} due, oldest {x['oldest_days']} days"))
        for cid in self._customers():
            s = self.l.score(cid)
            if s['label'] == 'Pause new credit':
                self.proposals.append(dict(id=secrets.token_urlsafe(8), kind='credit_limit', customer_id=cid,
                                           payload=dict(name=s['name'], limit='₹0', limit_paise=0), reason='; '.join(s['reasons'])))
        self.briefing = collections_brief(len(p['plan']), p['total'], self.l.collections_report(), self.lang)

    def _save(self, goal):
        db = self.l.db
        now = time.time()
        mode = self.mode if self.mode == 'basic' else f'ai:{self.model_used}'
        db.execute('INSERT INTO agent_runs VALUES(?,?,?,?,?,?,?)',
                   (self.run_id, goal, mode, self.lang, self.briefing, json.dumps(self.trace, ensure_ascii=False), now))
        # A new review replaces earlier proposals the owner has not acted on.
        db.execute("UPDATE agent_actions SET status='EXPIRED' WHERE status='PENDING'")
        for p in self.proposals:
            db.execute("INSERT INTO agent_actions VALUES(?,?,?,?,?,?,'PENDING',?,NULL)",
                       (p['id'], self.run_id, p['kind'], p['customer_id'], json.dumps(p['payload'], ensure_ascii=False), p['reason'], now))
        return inbox(self.l)


def _short(out):
    s = json.dumps(out, ensure_ascii=False)
    return s if len(s) <= 160 else s[:157] + '…'


def inbox(l: Ledger):
    db = l.db
    run = db.execute('SELECT id,mode,lang,summary,trace,created_at FROM agent_runs ORDER BY created_at DESC LIMIT 1').fetchone()
    acts = db.execute("SELECT id,kind,customer_id,payload,reason,status FROM agent_actions WHERE status='PENDING' ORDER BY created_at").fetchall()
    return dict(run=dict(id=run[0], mode=run[1], lang=run[2], briefing=run[3], trace=json.loads(run[4] or '[]'), at=run[5]) if run else None,
                actions=[dict(id=a[0], kind=a[1], customer_id=a[2], reason=a[4], status=a[5], **json.loads(a[3])) for a in acts])


def decide(l: Ledger, action_id: str, approve: bool):
    """Owner decision on a proposal. Approval runs the action through the same rules again."""
    a = l.db.execute("SELECT id,kind,customer_id,payload FROM agent_actions WHERE id=? AND status='PENDING'", (action_id,)).fetchone()
    if not a:
        raise ValueError('This suggestion was already handled.')
    kind, cid, payload = a[1], a[2], json.loads(a[3])
    l.db.execute('UPDATE agent_actions SET status=?, decided_at=? WHERE id=?', ('APPROVED' if approve else 'SKIPPED', time.time(), action_id))
    if not approve:
        l.event('owner', 'AGENT_SKIPPED', cid, detail=kind)
        return dict(ok=True, done=False)
    if kind == 'reminder':
        l.record_reminder(cid, payload.get('tone', 'gentle'))
        return dict(ok=True, done=True, kind=kind, message=payload['message'])
    if kind == 'credit_limit':
        l.event('owner', 'CREDIT_LIMIT', cid, detail=json.dumps(dict(limit=payload['limit'], limit_paise=payload['limit_paise']), ensure_ascii=False))
        return dict(ok=True, done=True, kind=kind)
    l.event('owner', 'AGENT_APPROVED', cid, detail=kind)
    return dict(ok=True, done=True, kind=kind, customer_id=cid)
