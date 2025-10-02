# news_hub.py (lightweight)
import os, re, time, json, math, hashlib, datetime, sqlite3, html, feedparser
from typing import List, Dict
from urllib.parse import urlparse
DB="news.db"
DDL='''PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS articles (id TEXT PRIMARY KEY, source TEXT, url TEXT, title TEXT, summary TEXT, content TEXT, tickers TEXT, sectors TEXT, published INTEGER, ingested INTEGER, sentiment REAL, stance TEXT, event_type TEXT, importance REAL, why TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS article_fts USING fts5(title, summary, content, tickers, sectors, url, content='', tokenize='porter');'''
def _connect(): con=sqlite3.connect(DB); con.row_factory=sqlite3.Row; return con
def init_db():
    con=_connect(); cur=con.cursor()
    for stmt in filter(None, DDL.split(';')): cur.execute(stmt)
    con.commit(); con.close()
RSS=['https://feeds.reuters.com/reuters/businessNews','https://feeds.reuters.com/reuters/marketsNews','https://www.nasdaq.com/feed/rssoutbound','https://www.marketwatch.com/feeds/topstories','https://feeds.a.dj.com/rss/RSSMarketsMain.xml','https://seekingalpha.com/market_currents.xml','https://www.federalreserve.gov/feeds/press_all.xml','https://home.treasury.gov/news/press-releases/all/rss','https://www.bls.gov/feed/news.rss','https://www.bea.gov/rss.xml','https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=&company=&owner=exclude&count=100&output=atom']
def fetch_rss(u):
    d=feedparser.parse(u); out=[]
    for e in d.entries:
        ttl=html.unescape(getattr(e,'title','') or ''); link=getattr(e,'link','') or ''
        summ=html.unescape(getattr(e,'summary','') or ''); pub=getattr(e,'published_parsed',None) or getattr(e,'updated_parsed',None)
        ts=int(time.mktime(pub)) if pub else int(time.time())
        out.append({'source':urlparse(u).netloc,'url':link,'title':ttl.strip(),'summary':_clean(summ),'published':ts})
    return out
def _clean(t): import re, html as h; return re.sub(r'\s+',' ', h.unescape(t or '')).strip()
def detect_tickers(text):
    c=set(re.findall(r'\b[A-Z]{1,5}\b', text or ''))
    bad={'THE','AND','FOR','WITH','FROM','THIS','WALL','STREET','USD','GDP','CPI','FED'}
    return sorted([x for x in c if x not in bad])
def detect_event_type(ttl, body):
    txt=(ttl+' '+body).lower()
    if any(k in txt for k in ['earnings','eps','q1','q2','q3','q4','beat','miss']): return 'earnings'
    if any(k in txt for k in ['guidance','outlook','forecast','cuts','raises']): return 'guidance'
    if any(k in txt for k in ['merger','acquisition','buyout','takeover','m&a','spinoff','spin-off']): return 'mna'
    if any(k in txt for k in ['cpi','ppi','payrolls','unemployment','inflation','fomc','rate hike','rate cut']): return 'macro'
    if any(k in txt for k in ['sec','doj','antitrust','fine','lawsuit','settlement','regulator','ftc','commission']): return 'regulatory'
    if any(k in txt for k in ['launches','unveils','product','service','feature']): return 'product'
    if any(k in txt for k in ['ceo','cfo','resigns','steps down','appointed']): return 'exec'
    return 'other'
def finbert_sentiment(text):
    import re; pos=len(re.findall(r'\b(beat|surge|record|raise|strong|bullish|expands|accelerate)\b', text.lower()))
    neg=len(re.findall(r'\b(miss|cut|lawsuit|downgrade|weak|bearish|slow|halt)\b', text.lower()))
    score=(pos-neg)/(1+pos+neg); stance='bull' if score>0.1 else ('bear' if score<-0.1 else 'neutral'); return float(score), stance
def importance_score(tickers, et, stance, hit):
    base=0.2; 
    if hit: base+=0.5
    if et in ('earnings','guidance','mna','macro','regulatory'): base+=0.2
    if stance!='neutral': base+=0.1
    return min(1.0, base)
def why_it_matters(tks, et, stance):
    core={'earnings':'Earnings shift expectations.','guidance':'Guidance alters forward estimates.','mna':'M&A changes competition.','macro':'Macro reprices rates/growth.','regulatory':'Regulation impacts strategy.','product':'Product affects growth.','exec':'Exec changes signal strategy.','other':'Contextual.'}.get(et,'Contextual.')
    s={'bull':'Positive','bear':'Negative','neutral':'Mixed'}[stance]; t=', '.join(tks[:6]) if tks else '—'
    return f"{core} Stance: {s}. Tickers: {t}."
def stable_id(source,title,url,ts): import hashlib; return hashlib.sha1(f"{source}|{title}|{url}|{ts}".encode()).hexdigest()
def ingest_once(watchlist: List[str], sources: List[str]=None, max_per_source=100):
    sources=sources or RSS; now=int(time.time()); con=_connect(); cur=con.cursor(); inserted=0; wl=set([x.upper() for x in (watchlist or [])])
    def add(a):
        nonlocal inserted
        body=f"{a['title']} {a.get('summary','')}"; tks=detect_tickers(body); et=detect_event_type(a['title'], body)
        sent, stance=finbert_sentiment(body); hit=bool(set([*tks]) & wl); imp=importance_score(tks, et, stance, hit)
        wid=stable_id(a['source'],a['title'],a['url'],a['published'])
        row=(wid,a['source'],a['url'],a['title'],a.get('summary',''),"",",".join(tks),"",a['published'],now,sent,stance,et,imp,why_it_matters(tks,et,stance))
        try:
            cur.execute("INSERT INTO articles (id,source,url,title,summary,content,tickers,sectors,published,ingested,sentiment,stance,event_type,importance,why) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", row)
            cur.execute("INSERT INTO article_fts (rowid,title,summary,content,tickers,sectors,url) VALUES (last_insert_rowid(),?,?,?,?,?,?)", (a['title'],a.get('summary',''),"",",".join(tks),"",a['url']))
            inserted+=1
        except sqlite3.IntegrityError: pass
    for s in sources[:50]:
        try:
            for it in fetch_rss(s)[:max_per_source]: add(it)
        except Exception: continue
    con.commit(); con.close(); return inserted
def search_news(query: str="", tickers: List[str]=None, limit=100):
    con=_connect(); cur=con.cursor()
    if query:
        cur.execute("SELECT a.* FROM articles a JOIN article_fts f ON a.rowid=f.rowid WHERE f.article_fts MATCH ? ORDER BY a.published DESC LIMIT ?", (query, limit))
    elif tickers:
        q='%'+('%'.join(tickers)).upper()+'%'; cur.execute("SELECT * FROM articles WHERE UPPER(tickers) LIKE ? ORDER BY published DESC LIMIT ?", (q, limit))
    else:
        cur.execute("SELECT * FROM articles ORDER BY published DESC LIMIT ?", (limit,))
    rows=[dict(r) for r in cur.fetchall()]; con.close(); return rows
def latest_digest_html(limit=50):
    rows=search_news(limit=limit)
    if not rows: return "<p class='muted'>No news ingested yet.</p>"
    import datetime as dt
    def fmt(ts): return dt.datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M')
    cards=[]
    for r in rows:
        cards.append(f"<div class='ncard'><div class='meta'>{fmt(r['published'])} • {r['source']} • {r['event_type']} • {r['stance']} • imp {r['importance']:.2f}</div><a href='{r['url']}' target='_blank' class='ttl'>{r['title']}</a><div class='sum'>{r.get('summary','')}</div><div class='why'>Why it matters: {r.get('why','')}</div><div class='tag'>Tickers: {r.get('tickers','')}</div></div>")
    return "<div class='newslist'>"+"\n".join(cards)+"</div>"
