"""Build an offline facility manager's inbox from completed inspection rounds."""
import argparse
from html import escape
from pathlib import Path
import json
from urllib.parse import quote, urlsplit


def write_board(folder):
    root = Path(folder).resolve()
    states = {'outside': ('압력 이상 의심', '현장 확인 요청'), 'review': ('판독 보류', '재점검 목록'),
              'inside': ('표시 범위 안', '정상 이력')}
    why = {'registered_not_seen':'등록 위치의 실물을 특정하지 못해 재점검을 요청했다.', 'no_reachable_view':'등록 기기를 확인할 촬영 위치에 접근하지 못했다.','clear_single':'한 장에서 바늘 끝과 녹색 띠가 보였고, 기울기를 보정한 뒤에도 판정이 일치했다.',
           'changed_view_agreement':'첫 위치의 근거를 보관하고, 다른 촬영 위치에서 같은 압력 상태를 다시 확인했다.',
           'station_agreement':'같은 촬영 구간에서 서로 다른 프레임이 같은 바늘 위치를 가리켰다.',
           'conflicting_frames':'관측 사이에 판정이 달라 현장 확인이 필요하다.',
           'ambiguous_asset':'화면 속 기기를 하나로 특정하기 어렵다.',
           'insufficient_evidence':'마지막 촬영에서도 판독에 충분한 근거를 확보하지 못했다.'}
    counts = dict.fromkeys(states, 0)
    cards = []
    items = []
    for path in sorted(root.glob('*/round.json')):
        r=json.loads(path.read_text())
        if r['status'] in states:
            fields_path=path.parent/'inspection-fields.json'
            fields=json.loads(fields_path.read_text()) if fields_path.is_file() else None
            queue=fields['queue'] if fields else r['status']
            items.append((queue,r,path,fields))
    for state,r,path,fields in sorted(items,key=lambda item:list(states).index(item[0])):
        counts[state]+=1
        desc,queue=states[state]
        extra=''
        if fields:
            from inspection_fields import LIFE,PRESSURE
            expiry=' · '.join(e['value'] for e in fields['dates'])
            desc='기한 경과 의심' if fields['expiry_state']=='expired' else (desc if state==r['status'] else '기한 확인 필요')
            extra=(f'<p>압력계 · {PRESSURE.get(r["status"],"보류")}　|　내용연한 · {escape(expiry)} {LIFE[fields["expiry_state"]]}</p>'
                   f'<a href="{quote((path.parent/"fields.html").relative_to(root).as_posix())}">압력계와 기한 표기 확대</a>')
        group=r['stations']; n=sum(len(rows) for rows in group)
        good=set(r['evidence']); display=[(i,row) for i,rows in enumerate(group,1) for row in rows if row['path'] in good]
        if not display:
            display=[(i,rows[-1]) for i,rows in enumerate(group,1) if rows][-2:]
        key=escape(r['asset']+'@'+r['recorded_utc'],quote=True)
        acknowledge=f'<button data-key="{key}">확인 요청 열람 표시</button>' if state=='outside' else ''
        source_url = r.get('source', '')
        source = ''
        if urlsplit(source_url).scheme in ('https', 'http'):
            source = '　·　<a href="'+escape(source_url, quote=True)+'">'+escape(r.get('sample_description', '촬영 출처'))+'</a>'
        figures=[]
        for i,row in display:
            ref=(path.parent/row['path']).resolve()
            prefix=quote(ref.relative_to(root).as_posix())
            if not all((ref/f).is_file() for f in ('original.png','evidence.jpg')):
                raise FileNotFoundError(ref)
            zoom=f'<img class="gauge" src="{prefix}/dial.png" alt="바늘과 녹색 띠 확대">' if (ref/'dial.png').is_file() and good else ''
            figures.append(f'<figure><div class="pic"><a href="{prefix}/original.png"><img src="{prefix}/evidence.jpg" alt="촬영 근거"></a>{zoom}</div><figcaption>촬영 위치 {i} · {"판독 근거" if good else "재점검 근거"}　<a href="{prefix}/original.png">원본</a></figcaption></figure>')
        if r.get('observation')=='last-observation.jpg' and (path.parent/'last-observation.jpg').exists():
            src=quote((path.parent/'last-observation.jpg').relative_to(root).as_posix());figures.append(f'<figure><div class="pic"><img src="{src}" alt="등록 위치 마지막 관찰"></div><figcaption>마지막 위치 확인 사진</figcaption></figure>')
        cards.append(f'<details class="{state}" {"open" if state=="outside" else ""}><summary><strong>{escape(r["asset"])}</strong><span>{escape(r["location"])}</span><b>{desc}</b></summary><div class="inside-card"><h2>{queue}</h2>{extra}<p>{why[r["reason"]]}</p><div class="gallery">{"".join(figures)}</div><div class="meta">사용한 촬영 위치 {len(group)}곳　·　처리한 프레임 {n}장　·　<a href="{quote(path.relative_to(root).as_posix())}">판독 기록</a>{source}</div>{acknowledge}</div></details>')
    html='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>InFrame 시설 점검함</title><style>
*{box-sizing:border-box}body{margin:0;background:#f4f5ef;color:#1b362f;font:16px/1.55 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo",sans-serif;word-break:keep-all}main{max-width:960px;margin:auto;padding:clamp(20px,5vw,60px) 20px}header{padding-bottom:20px;border-bottom:2px solid #244f40}.brand{color:#316b50;font-weight:750;font-size:19px}h1{font-size:clamp(36px,6vw,64px);letter-spacing:-.06em;line-height:1.1;margin:18px 0 12px}p,.meta,figcaption{color:#4f6257}.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:24px 0}.stats div{border-top:2px solid #7b9785;padding:10px 0}.stats b{display:block;font-size:34px}.stats div:first-child{border-color:#ae512d}.stats div:first-child b,.outside summary b{color:#983d1d}details{border:1px solid #d1dcd2;border-radius:10px;background:white;margin:10px 0}summary{cursor:pointer;display:flex;align-items:center;gap:15px;padding:16px 20px;flex-wrap:wrap}summary:before{content:"▸";color:#587963}details[open]>summary:before{content:"▾"}summary b{margin-left:auto}.inside-card{border-top:1px solid #dce4dd;padding:16px 20px}.inside-card h2{font-size:20px;margin:0}.gallery{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(245px,100%),1fr));gap:14px}figure{margin:0 0 12px}.pic{position:relative}.pic img{max-width:100%;width:100%;height:235px;object-fit:contain;background:#e8ede6}.pic .gauge{width:90px;height:90px;position:absolute;right:8px;bottom:10px;object-fit:contain;background:white;border:2px solid white;border-radius:4px}figcaption,.meta,footer{font-size:14px}.meta{padding:8px 0}a{color:#176443}button{border:1px solid #68866d;border-radius:5px;color:#214730;background:white;padding:8px 12px;margin-top:8px;cursor:pointer}button:disabled{color:#526258;cursor:default}footer{margin-top:24px;color:#617263}@media(max-width:550px){summary{gap:7px}summary span{order:3;width:100%}.stats{font-size:14px}}
</style><main><header><div class="brand">InFrame</div><h1>시설 점검함</h1><p>압력 이상 또는 표기 기한 경과가 의심되는 기기부터 확인하세요.</p></header>'''
    html += '<style>.stats button{display:block;text-align:left;width:100%;margin:0;border:1px solid #c4d1c8;padding:12px;background:white;font:inherit}.stats button[aria-pressed="true"]{outline:2px solid #316b50;background:#edf3ee}details[hidden]{display:none}</style>'
    html += '<nav class="stats" aria-label="점검 기록 분류">'+''.join(f'<button type="button" data-state="{k}" aria-pressed="{str(k=="outside").lower()}"><b>{counts[k]}</b>{states[k][1]}</button>' for k in states)+'</nav>'
    html += '<h2 id="queue">현장 확인 요청</h2><p id="empty" hidden>이 목록에 해당하는 기기가 없습니다.</p>'
    html += ''.join(card if 'class="outside"' in card.split('>',1)[0] else card.replace('<details ', '<details hidden ',1) for card in cards)
    html += '''<footer>압력계와 기기에 표기된 내용연한을 기록합니다. 열람 표시는 이 브라우저에 저장됩니다.</footer></main><script>
const filters=[...document.querySelectorAll('button[data-state]')];
function showQueue(button){
 for(const b of filters)b.setAttribute('aria-pressed',String(b===button));
 let count=0;
 for(const card of document.querySelectorAll('details')){card.hidden=!card.classList.contains(button.dataset.state);if(!card.hidden)count++;}
 document.querySelector('#empty').hidden=count>0;
 document.querySelector('#queue').textContent={outside:'현장 확인 요청',review:'재점검 목록',inside:'정상 이력'}[button.dataset.state];
}
for(const b of filters)b.addEventListener('click',()=>showQueue(b));showQueue(filters[0]);
for(const b of document.querySelectorAll('button[data-key]')){
 const key='inframe.inspection.read.'+b.dataset.key;
 function mark(){b.textContent='열람 완료';b.disabled=true}
 try{if(localStorage.getItem(key))mark()}catch{}
 b.addEventListener('click',()=>{try{localStorage.setItem(key,'1');mark()}catch{b.textContent='브라우저 저장 불가'}});
}</script></html>'''
    (root/'index.html').write_text(html,encoding='utf8')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('records',type=Path)
    write_board(p.parse_args().records)
