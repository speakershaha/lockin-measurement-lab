"""Static, offline view. Values passed here only after all checks succeeded."""
from pathlib import Path
from datetime import datetime

def render(report,old,rows,captures):
    def deg(a):
        if a=='': return '留空'
        return (f'{a:.6f}'.rstrip('0').rstrip('.') or '0')+'°'
    def show(batch,n):
        return deg(report[batch][1][n][0])
    def example(title,batch,n,fault):
        status,values=report[fault]
        assert values[n]==('','SUPPRESSED') and status=='MISMATCH'
        return (f'<tr><th>{title} <small>#{n}</small></th><td>{show(batch,n)}</td>'
                f'<td class="warn">{deg(old[fault,13][n][0])}</td><td class="ok">整批拦截</td></tr>')
    data=Path('exact.slots').read_bytes().splitlines()
    wave=[int(s.split()[0]) for s in data[2048:2176]]
    peak=max(map(abs,wave))
    points=' '.join(f'{j*300/127:.1f},{47-37*x/peak:.1f}' for j,x in enumerate(wave))
    i,q,gap,clip=rows['exact'][2]
    e=rows['extra']
    assert e[3][:2]==e[5][:2]
    before=captures['extra'][0][20].split()[-1]
    after=Path('erase_gap.bus').read_text('ascii').splitlines()[20].split()[-1]
    stamp=datetime.now().astimezone().isoformat(timespec='seconds')
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>锁相测量 | 什么时候能显示 0°</title>
<style>
:root{{color-scheme:light dark;--good:var(--success,light-dark(#00695b,#78e2ca));--bad:var(--destructive,light-dark(#a3371d,#ff9e87));--line:var(--border,light-dark(#d3dfe0,#384447));--sub:var(--muted-foreground,light-dark(#50616b,#afc0ca))}}
*{{box-sizing:border-box}}body{{font:15px/1.55 var(--font-sans,system-ui),"Microsoft YaHei",sans-serif;margin:16px auto;max-width:880px;color:var(--foreground,CanvasText)}}h1,h2,p,figure{{margin:0}}h1{{font-size:clamp(24px,4vw,34px);letter-spacing:-.04em;line-height:1.25;margin:7px 0}}h2{{font-size:18px;margin:20px 0 8px}}code,.mono,td{{font-family:var(--font-mono,Consolas),monospace;font-variant-numeric:tabular-nums}}small,figcaption,footer,.sub{{color:var(--sub);font-size:13px}}.ok,.label{{color:var(--good);font-weight:650}}.warn{{color:var(--bad)}}.label{{font-size:12px;letter-spacing:.1em}}.pair{{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin:14px 0 9px}}.tile{{border:1px solid var(--line);border-radius:var(--radius,10px);padding:16px;min-width:0}}.big{{font-size:27px;line-height:1.5;font-weight:700}}.signal{{display:flex;gap:20px;align-items:center;border-block:1px solid var(--line);padding:10px 0;margin:14px 0}}figure{{flex:1;min-width:0}}svg{{width:100%;height:91px;display:block}}table{{width:100%;border-collapse:collapse;white-space:nowrap;font-size:14px}}th,td{{text-align:right;border-bottom:1px solid var(--line);padding:7px 5px}}th:first-child{{text-align:left}}thead th{{font:13px/1.5 var(--font-sans,system-ui);color:var(--sub)}}.scroll{{overflow:auto}}footer{{border-top:1px solid var(--line);padding-top:12px;margin-top:16px}}summary{{cursor:pointer;font-weight:600}}details{{margin-top:14px}}.mono{{font-size:13px}}@media(max-width:540px){{.pair{{grid-template-columns:1fr;gap:8px}}.signal{{display:block}}.signal>div{{margin-top:10px}}.big{{font-size:23px}}th,td{{padding:6px 3px;font-size:12px}}}}@media print{{:root{{color-scheme:light}}body{{font-size:13px}}.tile,table{{break-inside:avoid}}}}
@supports (color:color-mix(in srgb,black,white)) {{
 :root{{--good:color-mix(in srgb,var(--success,light-dark(#00695b,#78e2ca)) 67%,var(--foreground,CanvasText));--bad:color-mix(in srgb,var(--destructive,light-dark(#a3371d,#ff9e87)) 77%,var(--foreground,CanvasText))}}
}}
.mono.big{{font-size:clamp(22px,3.7vw,27px)}}
</style></head><body><main>
<div class="label">锁相测量　·　离线仿真记录</div>
<h1>同一个 0°，什么时候可以显示？</h1>
<p>两个窗口的投影相同。一个完整，另一个少一拍。清掉缺口位，旧显示就会把两者混为一谈。</p>
<div class="pair">
<section class="tile"><div class="sub">干净批　extra #5　·　gap = {e[5][2]}</div>
<div class="big ok">{show('extra',5)}　通过核对</div><p>数学相位可显示，尚未校准。</p></section>
<section class="tile"><div class="sub">受损批　extra #3　·　gap = {e[3][2]} → 0</div>
<div class="big">拒绝显示</div><p>原始应留空，<span class="warn">旧路径误显 {deg(old['erase_gap',13][3][0])}</span>。</p></section></div>
<p class="sub">两窗 I = {e[3][0]}，Q = {e[3][1]}。总线事务 20（从 0 起）高字 <code>{before} → {after}</code>。握手记录先于注入封存，核对发现不符后，整批 16 窗留空，包括受损批的 #5。</p>
<div class="signal"><figure><svg viewBox="0 0 300 94" role="img" aria-label="正常窗前128个合成采样码">
<path d="M0 47H300 M75 3V91 M150 3V91 M225 3V91" fill="none" stroke="var(--line)" stroke-dasharray="4 3"/>
<polyline points="{points}" fill="none" stroke="var(--good)" stroke-linejoin="round" stroke-width="2"/></svg>
<figcaption>exact #2　·　前 128 槽，峰值 ±{peak} 码刻度</figcaption></figure>
<div><div class="sub">常规完整窗　·　ADC 端数学相位</div><div class="big mono ok">{report['exact'][1][2][0]:.6f}°</div>
<div class="mono">I = {i}　Q = {q}</div></div></div>
<h2>在接收器前注入错误</h2>
<div class="scroll"><table><thead><tr><th>故障与窗号</th><th>注入前</th><th>旧路径负对照</th><th>保护后</th></tr></thead><tbody>
{example('清缺口位','extra',3,'erase_gap')}{example('低字倒序','exact',2,'endian')}
{example('同段换帧','exact',4,'swap')}{example('清削顶位','exact',4,'clear_clip')}
{example('弱窗换入','exact',13,'swap7')}</tbody></table></div>
<p class="sub">MODE 13 与 14 一致。两者只要整批核验失败，均不调用相位函数。弱非零窗 #12 的 {show('exact',12)} 只作数学读数，零幅窗 #0 无定义。</p>
<h2>这次运行实际检验了什么</h2>
<p>合成槽位 → 原核与无损核 → RTL 外设和 MMIO → 文件桥 → 主机 C 队列 → 批次核验 → 相位。标量 C 和整数分桶另行核对，均不向接收器提供答案。</p>
<p><strong>4 次 RTL × 16 窗 × 2 种编码</strong>，128 次干净帧比对一致，含重复输入。另在出队后逐一翻转 3,072 个位次，全部被拦截。</p>
<h2>把同一处错误移到采集之前</h2>
<p>第 5 次仿真把缺失槽提前补成有效的零。两种编码的接收记录均与清位实验逐字节相同，但此时握手记录也没有缺口，保护入口会显示 <strong class="warn">0°</strong>。它无法知道采集端漏报了什么。</p>
<details><summary>查看代价、信任边界和复跑方法</summary>
<p>每批 192 B 载荷外加 32 B 摘要，另传标识再加 8 B。需等整批到齐。依赖可信的源端摘要和预期批号，无法抵御连同标识和证据的整批重放。相同载荷互换和前端漏标削顶仍能通过。</p>
<p>需 Python 3.10+、GCC、Icarus Verilog 与 vvp。进入仓库根目录，执行 <code>python run.py "../new run"</code>，打开新目录的 demo.html。检查 regression.log 与 guarded.csv。</p></details>
<footer>生成于 {stamp}　·　静态记录，打开页面不重算。合成输入与故障注入，仅主机仿真，未接实物。AI 辅助实现、测试与说明。未授予开源许可。</footer>
</main></body></html>"""
