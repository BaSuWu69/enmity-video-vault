"""EnmityXD Video Vault auto-updater.

Runs on GitHub Actions every few hours. Reads the channel's public YouTube feed
(latest ~15 uploads), sorts any new video / short / live stream into a section,
refreshes view counts, and writes latest.json. The site reads latest.json on every visit.
"""
import json, re, sys, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path

CHANNEL_ID = "UCozbwWYgWuJ2_soSnHgad3w"  # EnmityXD (@Enmity07)
FEED = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"
HERE = Path(__file__).parent
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015", "m": "http://search.yahoo.com/mrss/"}

OTHER = r'arknights|endfield|zenless|\bzzz\b|genshin|honkai|star rail|black ?myth|wukong|silksong|hollow ?knight|last of us|dark souls|007|first light|neverness|\bnte\b|gta|amenti|wuchang|phantom blade|silver palace|horror|scariest|elden|valorant|fortnite|minecraft|ghost of|god of war|spider-?man|resident evil|stellar blade|marvel|duet night|blue protocol|tower of fantasy|punishing gray|\bpgr\b|limbus|nikke|\bananta\b|\bazur\b'
RULES = [
    ('reacts', r'(gacha|convene) animation'),
    ('endgame', r'\btoa\b|tower of adversity|whiwa|wiwa|hologram|middle tower|f2p clear|\bclear\b|points|diff \d|illusive|depths|boss rush|doubled pawns|thousand gateways|tower'),
    ('news', r'update|livestream|recap|dev stream|preview|version \d|\bv ?\d|patch|astrites? count|pull count|rerun banner|changes|revealed|leak|new characters|everything (you|in \d)|announce|free pulls|ps5'),
    ('advice', r'pull or skip|should you|which (character|resonator)|worth|must pull|don.t pull|best value|do you (really )?need|before watching|saving for|gonna pull|who is (really )?the best|which is better|need to pull'),
    ('guides', r'build|guide|how to|farm|explain|best (echo|weapon|team|way)|rotation|tips|mechanic|pre ?farm|reactions? in|comprehensive|tutorial|under \d+ (sec|min)'),
    ('reacts', r'trailer|reaction|cinematic|lore|theory'),
    ('showcase', r'damage|\bdmg\b|\bs0\b|\bs6\b|\bs5\b|showcase|\bedit\b|account review|\bbroken\b|nuke'),
    ('pulls', r'pull|convene|50[/ -]?50|pity|luck|gacha god|summon|first 10|finally got|got .* in|\bwon\b|lost 50'),
    ('reacts', r'react|trailer|cinematic|main quest|story|lore|cinema|cast|animation|teaser'),
    ('fun', r'\bcar\b|unbox|setup|q ?n ?a|qna|noodle|buldak|vlog|irl|subs special|room tour|chair|giveaway|surprise|birthday|monitor|pc build'),
]


def clean(t):
    t = re.sub(r'🔴|//\s*enmity\s*x?d?', '', t, flags=re.I)
    t = re.sub(r'\s*#\S*', '', t)
    t = re.sub(r'^\(\s*hindi\s*\)\s*', '', t, flags=re.I)
    t = re.sub(r'\s+', ' ', t)
    return t.strip(' |-–')


def category(raw):
    tl = raw.lower()
    if re.search(OTHER, tl) and not re.search(r'wuthering|wuwa', tl):
        return 'other'
    t = clean(raw).lower()
    for key, rx in RULES:
        if re.search(rx, t):
            if key == 'showcase' and re.search(r'pull|convene|50.?50', t):
                return 'pulls'
            return key
    return 'fun'


def kind(title, link, desc):
    if '/shorts/' in link:
        return 'S'
    if '🔴' in title or re.search(r'watching the stream', desc or '', re.I):
        return 'V'
    return 'L'


def short_views(n):
    n = int(n)
    for div, suf in ((1_000_000, 'M'), (1_000, 'K')):
        if n >= div:
            x = n / div
            return (f'{x:.1f}'.rstrip('0').rstrip('.') if x < 10 else f'{int(x)}') + suf
    return str(n)


def read_feed(path=None):
    if path:
        return Path(path).read_text(encoding='utf-8')
    req = urllib.request.Request(FEED, headers={'User-Agent': 'Mozilla/5.0 (vault-updater)'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode('utf-8')


def main():
    xml = read_feed(sys.argv[1] if len(sys.argv) > 1 else None)
    root = ET.fromstring(xml)
    page = (HERE / 'index.html').read_text(encoding='utf-8')
    base_ids = set(re.findall(r'\["([\w-]{11})",', page))
    out_path = HERE / 'latest.json'
    data = json.loads(out_path.read_text(encoding='utf-8')) if out_path.exists() else {'new': [], 'views': {}}
    new = {v['id']: v for v in data.get('new', [])}
    views = dict(data.get('views', {}))

    for e in root.findall('a:entry', NS):
        vid = e.findtext('yt:videoId', namespaces=NS)
        raw_title = e.findtext('a:title', namespaces=NS) or ''
        link_el = e.find('a:link', NS)
        link = link_el.get('href') if link_el is not None else ''
        desc = e.findtext('m:group/m:description', namespaces=NS) or ''
        stat = e.find('m:group/m:community/m:statistics', NS)
        v = short_views(stat.get('views')) if stat is not None and stat.get('views') else ''
        if not vid:
            continue
        if vid in base_ids:
            if v:
                views[vid] = v
            continue
        k = kind(raw_title, link, desc)
        new[vid] = {
            'id': vid,
            't': clean(raw_title),
            'k': k,
            'v': v,
            'p': e.findtext('a:published', namespaces=NS),
            'c': 'live' if k == 'V' else (new.get(vid, {}).get('c') or category(raw_title)),
        }

    result = {'new': sorted(new.values(), key=lambda x: x['p'] or '', reverse=True), 'views': views}
    text = json.dumps(result, ensure_ascii=False, indent=1) + '\n'
    if not out_path.exists() or out_path.read_text(encoding='utf-8') != text:
        out_path.write_text(text, encoding='utf-8')
        print(f"latest.json updated: {len(result['new'])} new videos, {len(views)} view counts")
    else:
        print('No changes')


if __name__ == '__main__':
    main()
