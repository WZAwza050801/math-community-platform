"""Independent HX report, facts frozen at 2026-12-03.
Run: zcode-python -I hx-presentation-current-20261203.py
Requires existing reportlab, pypdf, Pillow, fontTools, pdfplumber, pypdfium2.
Only writes the sibling current PDF and hx-presentation-assets/current-20261203/.
Never imports the old generator, overwrites old evidence, or starts a service.
Screenshots are copied once with hashes; subsequent builds use bundled copies.
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import re
import shutil
from html import escape

from PIL import Image as PILImage, ImageOps, ImageDraw
from fontTools.ttLib import TTFont as FontToolsFont
from pypdf import PdfReader
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, Table, TableStyle
from reportlab.lib.styles import ParagraphStyle

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent.parent
WORKSPACE = PROJECT.parent
ASSETS = ROOT / 'hx-presentation-assets' / 'current-20261203'
OUTPUT = ROOT / 'hx-presentation-current-20261203.pdf'
DATE = '2026-12-03'
COLORS = {k: HexColor(v) for k, v in {
    'bg': '#F5F7F6', 'ink': '#16323C', 'teal': '#17647A',
    'muted': '#526873', 'rule': '#CBD9DC', 'wash': '#E5EFF0',
    'amber': '#895E25', 'white': '#FFFFFF',
}.items()}
PROTECTED = [ROOT / 'hx-presentation.pdf', ROOT / 'hx-presentation.py', ROOT / 'hx-evidence.md']
SOURCES = [
    ('E01', '当前迭代与测试分批回执', 'ITERATION_L184.md', '顶部HX续接；12-03阅读、编辑、审核、治理；发布准备只读核查。'),
    ('E02', '六栏验收台账', 'docs/tuesday-demo/acceptance.md', '顶部HX各行；结果与环境、剩余条件分别记录。'),
    ('E03', '历史报告及12-03增量', 'docs/tuesday-demo/hx-evidence.md', '第89–100行真实GUI补记；其余12-02记录保留为历史。'),
    ('E04', '产品与编号决策', 'DECISION_AMENDMENT_2026-11-28.md', '第122–130行CC98/MSE与数学编辑决策；W8前置护栏。'),
    ('E05', '新闻截图批次', 'docs/tuesday-demo/news-long-thread-hb-record.md', 'Windows、v6冻结、合成库、匿名Chrome158；旧新闻hash链接局限。'),
    ('E06', '编辑器截图批次', 'docs/tuesday-demo/public-catalog-record.md', '合成批准快照→发起讨论；旧批次双视口、提交键盘回退。'),
    ('E07', '回退边界', 'docs/rollback-boundaries.md', '旧快照重新公开、旧版读升级库等风险；不授权回退。'),
    ('E08', '回退演练源', 'ops/rollback_rehearsal.py', 'rollback_ready固定为False；合成演练不能授权实际回退。'),
]
COORDINATOR_RECEIPT = {
    'id': 'E09', 'kind': 'coordinator_message', 'date': DATE,
    'description': '本轮协调交接，非仓库已存GUI回执；事实锁定于制报前收到的消息。',
    'screenshots': [
        {'role':'synthetic_staff_trace','path':r'C:\Users\31168\.zcode\cli\artifacts\sess_d706a699-9b27-40ba-8146-95a591846599\call_a221ca1b67034055b4a605c807d8a342-tool-result-53330407-2e4b-4688-b97a-0ee3a771ab26.png','visual_review':'PENDING'},
        {'role':'author_filter','path':str(ROOT/'l189-w804'/'w804-author-filter-1280.png'),'visual_review':'PENDING'},
    ],
    'facts': [
        'W8-04：Space已选匿名，发表按钮Enter已实际提交；快照确认匿名第3楼及n^2=16。',
        '按页面href直接导航作者筛选，仅实名第2楼；匿名第1/3楼排除。',
        '筛选链接press Enter未导航；18988独立合成实例/staff/discussions/117版本4，站务UI读验仅匿名第1/3楼对应合成身份，并有公开原楼链接。',
        '站务及作者筛选截图均未目视批准；整卡不以阶段读验宣称完成。',
        '截图已产生，但当前模型不支持image input；不记视觉通过。',
        'W8-06只读核对：JPG/WebP/GIF主链已落地，HX历史197全文件与独立103定向结果分批；专项GUI未验。',
        'W8-15：恢复密码已有；生日、性别、QQ缺；真实注册时间未统一。',
        '当前版授权独立新py/pdf及current-20261203素材；历史PDF、旧源和hx-evidence不改。',
    ],
}
SHOTS = [
    {'id':'home','category':'首页与专题入口','source':'g23-a11y/audit-home-1440.png','file':'01-home.png','era':'12-03可访问性批次留档；并非本次重新拍摄','evidence':'E01：g23-a11y，共11张；同批首页/专题目录交互。','gap':'当前全部首页状态未逐一目视核对；不推断真实设备效果。'},
    {'id':'discussion','category':'讨论阅读','source':'g23-a11y/audit-102-1440.png','file':'02-discussion.png','era':'12-03可访问性批次留档；合成讨论102','evidence':'E01/E02：讨论分段、公式与原楼回链；与g23-a11y截图分批对应。','gap':'截图不证明所有分段控件状态；12-03真实点击回执另见E01。'},
    {'id':'problem','category':'问题档案入口','source':'g23-a11y/audit-problems-1440.png','file':'03-problems.png','era':'12-03可访问性批次留档；公开合成档案列表','evidence':'E01/E02：Q-A/Q-B、来源与时间线真实点击回执。','gap':'本图为列表，详情和时间线的当前截图未纳入；不能将待核验写成已解决。'},
    {'id':'news','category':'新闻','source':'news-long-thread-hb-1000-390.png','file':'04-news-historical.png','era':'历史HB批次：v6冻结代码、合成库、390×844模拟视口','evidence':'E05及news-long-thread-hb-browser.py第22–40行：/news/news-demo-01截图。','gap':'缺12-03新闻当前实截图；本图只说明旧批次真实页面，不证明当前筛选或发布通过。'},
    {'id':'editor','category':'数学编辑与投稿入口','source':'catalog-compose-entry-v3-1100.png','file':'05-editor-historical.png','era':'历史catalog-compose v3：合成批准快照发起讨论页','evidence':'E06及catalog-compose-browser.py第23–29行：进入讨论编辑后拍摄。','gap':'缺12-03 MathLive/九模板/有限可视编辑当前实截图；其GUI事实以E01回执为准。'},
    {'id':'account','category':'个人中心','source':'g23-a11y/audit-account-1440.png','file':'06-account.png','era':'12-03可访问性批次留档；HX合成账号','evidence':'E01/E02：个人中心五区块、偏好、阅读记录；恢复实现另行分批。','gap':'截图不能证明真实邮件、身份或完整账号恢复投递。'},
    {'id':'staff','category':'站务与治理','source':'w24-staff-queue.png','file':'07-staff.png','era':'12-03 W24批次：HX合成举报队列','evidence':'E01/E02：W24/W25举报、裁决与独立申诉；独立双站务实例分开记录。','gap':'队列截图不证明双人复核整链；自举报与留白观察项保留。'},
]
HEADERS = ['任务编号', '完成条件', '实际结果', '日期与验证环境', '证据来源', '未完成或外部依赖']
ROWS = [
 ['W04 / W33','统一导航与响应式页面可使用','首页→栏目→四专题目录→数论→讨论102真实点击；分段、只看楼主与跳楼有回执。','12-03；Windows / Playwright MCP；HX合成库。','E01/E02；本报告04–05页；图01/02。','真实设备、完整视觉、其他浏览器待验。'],
 ['W09 / W10 / W14 / W29 / W30','问题、来源、讨论与时间线保持可追溯','新闻→102第3楼→Q-A→source-01→原楼；Q-B锚点与撤回事件可回查。','12-03；HX合成Q-A/Q-B；真实点击。','E01/E02；本报告03/06页；图03。','真实来源与数学核验；总体核验授权GUI、冲突裁决待验。'],
 ['W12 / W13 / W14','搜索筛选语义、空态与公开性清楚','“紧性”范围/专题/类型组合有命中及空态；URL条件核对。','12-03；Playwright MCP；合成内容。','E01/E02搜索GUI条目；本报告03页。','全量检索、分页/性能与权限全矩阵待验。'],
 ['W27 / W28 / W31','新闻来源、发布、撤下与会员投稿完整','缺来源发布422；补来源后发布、撤下与投稿有GUI分批回执；日期/类型筛选已验。','12-03；18976当时旧进程已有路由＋热模板。','E01/E02；图04仅历史HB，来源E05。','当前新闻截图缺；真实数据导入、批量分页与内容授权待验。'],
 ['W18 / W21 / W33；W3 / W8-08','源码、数学预览与可视模式保真','九模板、KaTeX行内/块级、MathLive键盘回写；有限单叶可视编辑及撤销/草稿分批验证。','12-03；HX合成；真实GUI与Node合成测试分开。','E01/E02；本报告08/11/13页；图05历史E06。','完整双向无损、真实IME、最新控制器修复后的GUI待验。'],
 ['W18 / W20','数学投稿→待审→批准→公开','含勒让德符号与S(p)的主题投稿，站务理由批准后公开，通知“已公开”。','12-03；18976已有路由；合成作者/站务。','E03第94–98行；E01/E02投稿GUI。','真实身份/内容授权；不以局部路径认定整卡完成。'],
 ['W19 / W20','退回、修订、重投、批准保留审计','待审回复退回→作者重投v3→公开第2楼；第二轮退回P2与通知分类P3修复留证。','12-03；18977当前树独立变体，验后停止。','E01 W19关闭条目；E03环境提醒。','当时18976路由冻结404；现场须核服务版本，不能套用旧进程。'],
 ['W21 / W33','附件上传、预览、下载一致且授权正确','真实文件选择器→插入→发表；三页PDF翻页、缩放、文字层及跨身份下载字节一致。','12-03；合成文件；1440/390模拟视口。','E01/E02 W21；w21-pdf-3page-1440/390.png。','20MB/并发/真机沿用历史边界；resize重绘观察保留。'],
 ['W19 / W22 / W8-03','反馈与点赞、举报、处罚严格分开','负反馈重复幂等、撤回、读者/作者隔离；与赞同独立并存；两身份风评账本零污染。','12-03；真实点击；HX合成双身份。','E01/E02 W22；E03第95行。','非数学结论、非处罚；不以该路径销整卡。'],
 ['W16 / W17 / W8-15','账户恢复与个人资料分别验收','恢复密码已有；SMTP等待P2修复为响应后投递。实施批13/77项，独立审查未复跑。','12-03；合成SMTP/ASGI；非真实发信。','E01恢复修复13/77及独立审查；图06；E09资料缺口。','生日/性别/QQ缺，真实注册时间未统一；投递非持久，真实邮箱/身份待验。'],
 ['W24 / W25 / W26','治理可追溯、限制生效与独立申诉','举报→裁决扣分/限制→作者申诉→另一站务撤销；原处理人不能复核。','12-03；HX及独立双站务合成实例分批。','E01/E02治理；图07；w25-reversed.png。','真实论坛/多角色授权；自举报策略和站务留白观察未销项。'],
 ['W8-04','匿名显示、筛选、追溯全链一致','Space选匿名＋Enter已发表；匿名第3楼n^2=16；href筛选仅实名第2楼；站务UI追溯仅匿名1/3楼对应合成身份及原楼。','12-03协调交接；18988独立合成实例，站务页版本4。','E09本轮消息；两张截图路径与校验指纹随来源清单。','筛选链接Enter未导航；两图未目视；整卡仍不宣称完成。'],
 ['W8-01 / W8-02 / W8-11 / W8-12','扩展卡按各自前置与回执验收','投票、私信、年度回顾、粉丝/二级标签已有独立阶段交付；互不替代。','12-03各L189隔离实例；不与HX混作同库。','E01相应卡末段；E02各独立验收行。','以原卡回执为准；不能因本报告归组称W8全部完成。'],
 ['W8-05～10 / W8-13～14','受限内容、媒体、缓存、偏好具全链保护','W8-06 JPG/WebP/GIF主链已落地：HX历史197全文件、独立103定向分批；其余按授权、撤下、换号及同意分别推进。','不同批次/实例；197与103不相加为一次总回归。','E01/E02分批回执；E09图片只读核对；E04各卡定义。','W8-06专项GUI未验；完整无损、跨端/真实IME/真机仍有缺口。'],
 ['W8-16～21','积分/IP/批量治理/签到/推广/娱乐满足护栏','有可复用账户/审计/偏好基础；本轮只读映射不等于六卡已实现或开放。','当前源码/策略只读核对；未做产品写入。','E04第65–98行及发布门槛；不得混淆W21与W8-21。','书面非金融结论、隐私批准、双人复核、隔离策略与独立写域待落实。'],
 ['W32 / W34 / W35 / W36','部署、负载、打包与远端对齐可核验','合成SQLite/PG与历史node01负载有记录；GitHub只读HTTP401；正式当前服务器未验。','12-03发布准备只读核查；未部署。','E01发布准备；本报告14页。','脏树/未跟踪证据、正式许可与包验证、预发布持续运行待验。'],
 ['W37 / W38～40','一致备份与安全回退满足放行条件','局部恢复演练有记录；rollback_ready=false，旧快照重曝内容和旧代码泄露风险未解决。','已有合成离线演练；本轮未实际回退。','E07/E08；E01发布准备；本报告14–15页。','停写、一致快照、语义对账、权限/缓存/恢复时限仍需独立验收。'],
 ['三套卡 / 阶段展示','编号可追溯、5–8分钟且可离线说明','16页中文主报告＋六栏矩阵/来源附录；七类真实图，其中新闻/编辑为明确历史图。','12-03制报；实际逐页渲染；目视交主线。','E01～E09；manifest/validation/renders。','W3≠W03；不新增卡号、不宣称全部完成；视觉尚待最终复核。'],
]
PAGES = [
 ('阶段结论：可以展示什么', [
  ('已获得的阶段价值','把“寻找问题—阅读证据—展开讨论—数学写作—审核公开”串成可说明的路径。现有闭环主要来自隔离合成环境，便于复查交互，不能替代真实数学结论或正式试用验收。'),
  ('当前版比旧版更新在哪里','本版纳入12-03真实浏览器点击、MathLive键盘回写、投稿审核、退回重投、附件一致性和治理回执。旧12-02 PDF仍保留，旧图与旧测试不改写为当前证据。'),
  ('判断边界','CC98社区框架＋MSE数学阅读是落地方向。完整无损双模式、真实邮件/身份、真机、完整视觉与正式服务器仍有依赖；W8-04仍未完成GUI全链。'),
  ('资料口径','事实截至2026-12-03。本报告不以浮动HEAD代表已提交发布版本，不把工作树源码、进程加载版本和历史冻结环境混为一体。证据索引见附录E01–E09。'),
 ]),
 ('两条路径：从阅读到公开讨论', [
  ('路径A · 阅读与知识导航','首页 → 新闻详情 → 讨论102第3楼 → 相关问题Q-A → 来源source-01 → 原楼回程。Q-B详情另有陈述、假设、来源、时间线锚点；撤回事件保持互引，整体状态仍为“待核验”。'),
  ('路径B · 数学写作与审核','编辑Markdown/LaTeX → KaTeX实时预览/MathLive回写 → 提交待审 → 站务理由批准 → 公开主题/回复 → 通知与原楼阅读。退回重投是独立变体实例回执，不套用当时的旧常驻进程。'),
  ('每条路径都有“回去”的入口','阅读保留来源与楼层上下文；写作保留源码、草稿、审核理由与版本。附件预览和下载指向同一份合成原件；读者/作者身份与操作回执分开核对。'),
  ('如何现场取舍','七分钟只演示一段阅读和一段数学写作；不要逐项追求全站功能。若运行版本或网络不符，转到本PDF及对应截图，明确这是既有回执说明。'),
 ]),
]
LAYOUT = []
TEXTS = []


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def style(size=12.5, leading=None, color='ink', font='CurrentSong'):
    return ParagraphStyle('current', fontName=font, fontSize=size,
        leading=leading or size * 1.57, textColor=COLORS[color], wordWrap='CJK',
        spaceBefore=0, spaceAfter=0, allowWidows=0, allowOrphans=0,
        splitLongWords=True)


def paragraph(text, size=12.5, color='ink', font='CurrentSong'):
    TEXTS.append(text)
    return Paragraph(escape(text).replace('\n', '<br/>'), style(size, color=color, font=font))


def draw_text(c, text, x, y, width, size=12.5, color='ink', font='CurrentSong'):
    p = paragraph(text, size, color, font)
    _, h = p.wrap(width, 10000)
    if y-h < 58:
        raise ValueError(f'Text overflow page {c.getPageNumber()}: {text[:50]} y={y-h}')
    p.drawOn(c, x, y-h)
    LAYOUT.append({'page': c.getPageNumber(), 'kind':'text', 'box':[x,y-h,width,h]})
    return y-h


def base(c, title, section='阶段报告', landscape_page=False):
    w,h = landscape(A4) if landscape_page else A4
    c.setPageSize((w,h))
    c.setFillColor(COLORS['bg']); c.rect(0,0,w,h,fill=1,stroke=0)
    c.setStrokeColor(COLORS['rule']); c.line(42, h-65, w-42, h-65)
    c.line(42,49,w-42,49)
    c.setFillColor(COLORS['teal']); c.setFont('CurrentHei',9)
    c.drawString(42,h-36,'数学研究平台  /  独立当前版  /  '+section)
    c.setFont('CurrentSong',8.8); c.setFillColor(COLORS['muted'])
    c.drawString(42,32,'事实截至 '+DATE+' · 合成验收与正式运行分开 · 待主线目视复核')
    c.drawRightString(w-42,32,str(c.getPageNumber()).zfill(2))
    y = draw_text(c,title,42,h-86,w-84,23,'ink','CurrentHei')
    return y-25


def block(c, heading, text, y, width=None, x=42):
    width = width or A4[0]-84
    y = draw_text(c,heading,x,y,width,14,'teal','CurrentHei')-9
    return draw_text(c,text,x,y,width,12.3)-23


def ordinary(c,title,blocks,source_note='证据：E01/E02；各批测试、环境与未完项详见六栏矩阵。'):
    y=base(c,title)
    for heading,text in blocks:
        y=block(c,heading,text,y)
    if source_note:
        draw_text(c,source_note,42,min(y,104),A4[0]-84,9,'muted')
    c.showPage()


def cover(c):
    w,h=A4
    c.setFillColor(COLORS['ink']); c.rect(0,0,w,h,fill=1,stroke=0)
    c.setFillColor(COLORS['teal']); c.rect(0,h-20,w,20,fill=1,stroke=0)
    draw_text(c,'学院阶段展示与证据报告',48,h-76,w-96,14,'wash','CurrentHei')
    draw_text(c,'数学研究平台\n从问题阅读到数学讨论',48,h-181,w-96,33,'white','CurrentHei')
    draw_text(c,'CC98 社区框架 ＋ MSE 数学阅读\n两条真实交互路径 · 七类页面截图 · 卡片证据矩阵',48,h-356,w-96,16,'wash')
    draw_text(c,'独立当前版  /  2026-12-03\n16页中文主报告 ＋ 六栏矩阵与来源附录\n面向学院书记与教师 · 现场讲解5–8分钟',48,300,w-96,13.5,'white')
    draw_text(c,'阶段证据，不作全部卡完成或正式上线结论。\n历史PDF与证据增量保留；本版逐页渲染后交主线目视复核。\n正式演示日期未指定。',48,161,w-96,11,'wash')
    c.showPage()


def prep_shots():
    result=[]
    for info in SHOTS:
        src=ROOT/info['source']; dest=ASSETS/info['file']
        candidate=dest if dest.exists() else src
        if not candidate.exists():
            result.append({**info,'available':False}); continue
        with PILImage.open(candidate) as im:
            fmt,size,mode=im.format,im.size,im.mode
            im.verify()
        if not dest.exists(): shutil.copyfile(src,dest)
        if src.exists() and digest(src)!=digest(dest):
            raise ValueError('Source screenshot changed; retain snapshot and reconcile explicitly: '+str(src))
        result.append({**info,'available':True,'original_path':str(src),
            'copy':info['file'],'sha256':digest(dest),'width':size[0],
            'height':size[1],'format':fmt,'mode':mode,'bytes':dest.stat().st_size})
    return result


def screenshot_page(c,shot):
    titles={
      'home':('入口：社区导航与数学内容并行','CC98式社区入口在本站外壳落地：首页、栏目、专题目录和讨论阅读相互连接。这里展示的是合成环境的已有页面，不是校园正式门户。'),
      'discussion':('讨论：读公式，也能回到原楼','按楼层、分段与作者范围组织长讨论；KaTeX公式与源码回退共存。来源、问题与楼层互链让阅读不脱离依据。'),
      'problem':('问题档案：状态必须有证据','列表进入公开档案，详情承载陈述、假设、来源和时间线。“形式化核验某个特例”不会自动把整体问题改成已解决。'),
      'news':('新闻：保留来源和讨论上下文','12-03已留新闻筛选、缺来源拒绝发布、发布撤下与会员投稿回执。当前图沿用历史批次，只补充真实页面类别，不代替本轮截图。'),
      'editor':('编辑：默认源码与实时预览','12-03已留九模板、行内/块级KaTeX、MathLive真实键盘回写与工具栏回执。图为较早的真实发起讨论页，当前数学控件截图仍缺。'),
      'account':('个人中心：偏好、记录与账户边界','五区块与外观、昵称隐私、最近阅读操作已有GUI回执。找回/重置已有实现及响应后投递修复，真实邮件与校园身份仍待接入。'),
      'staff':('站务：处理理由与独立申诉','举报、裁决、限制与申诉沿审计链记录；数学阅读反馈不进入处罚账本。原处理人不能复核自己的决定，独立站务变体另留环境。'),
    }
    title,explanation=titles[shot['id']]
    y=base(c,title,'七类页面 / '+shot['category'])
    y=draw_text(c,explanation,42,y,A4[0]-84,12.3)-14
    if shot['available']:
        iw,ih=shot['width'],shot['height']; maxw=A4[0]-84; maxh=405
        scale=min(maxw/iw,maxh/ih); w,h=iw*scale,ih*scale
        x=(A4[0]-w)/2; top=y
        c.setFillColor(COLORS['white']);c.rect(x-1,y-h-1,w+2,h+2,fill=1,stroke=0)
        c.drawImage(str(ASSETS/shot['copy']),x,y-h,w,h,mask='auto',preserveAspectRatio=True)
        LAYOUT.append({'page':c.getPageNumber(),'kind':'image','box':[x,y-h,w,h],
            'id':shot['id'],'ratio_error':abs((w/h)/(iw/ih)-1)})
        y-=h+13
    else:
        y=draw_text(c,'截图缺失：此类页面暂不以图像证明，保留证据缺口。',42,y,A4[0]-84,14,'amber')-20
    y=draw_text(c,'图源/环境：'+shot['era'],42,y,A4[0]-84,9.5,'teal')-7
    y=draw_text(c,shot['evidence'],42,y,A4[0]-84,9,'muted')-7
    y=draw_text(c,'边界：'+shot['gap'],42,y,A4[0]-84,9,'amber')-7
    draw_text(c,'本图已按实际格式/哈希核对并等比嵌入；模型图像输入不可读，目视结果待主线。',42,y,A4[0]-84,8.8,'muted')
    c.showPage()


def build_main(c,shots):
    cover(c)
    for title,blocks in PAGES:ordinary(c,title,blocks)
    for shot in shots:screenshot_page(c,shot)
    ordinary(c,'数学闭环：能做与仍不能替代的事',[
      ('输入与预览','默认Markdown/LaTeX源码＋实时预览，桌面分栏，窄屏切换。12-03真实操作覆盖九公式模板、KaTeX行内/块级和MathLive输入x^2+y^2后回写源码；工具栏格式、媒体、表情与楼层引用分批留证。'),
      ('从草稿到公开阅读','数学主题投稿含勒让德符号与S(p)求和公式，经待审、站务理由批准、公开列表和通知。附件真实选择→插入→发表；三页PDF翻页、文字层、缩放和下载字节一致有独立回执。'),
      ('有限可视编辑的边界','单text叶允许编辑并同步源码；公式、结构、换行等受保护。撤销、重做、草稿和模式切换已有部分真实GUI及合成回归；最新草稿P2修复后尚待GUI补验。'),
      ('不扩大为数学或全端结论','完整Markdown/可视双向无损仍未完成。真实中文IME、数学复制全矩阵、真机和完整视觉待验；KaTeX渲染不代表命题已证明。'),
    ])
    ordinary(c,'账户、反馈与治理：三条账分开',[
      ('个人账户','找回/重置已有一次性令牌、到期/限频、事务改密与旧会话撤销；SMTP同步等待P2已改响应后投递。实施批13/77项与独立源码审查分层记载，进程内任务不保证持久送达。'),
      ('阅读反馈','赞同与非惩罚性负反馈可独立并存、撤回及换号保留；重复操作幂等。双身份风评账本零污染有GUI回执；举报和处罚不能冒充点踩。'),
      ('站务与申诉','合成环境中举报、裁决、发表限制、作者申诉与另一站务撤销形成闭环。双站务独立实例不等于正式系统已具备角色授予和多名额配置。'),
      ('匿名仍在续验','W8-04：Space选匿名、Enter已提交，确认匿名第3楼n^2=16；href筛选只剩实名第2楼。18988独立合成实例站务页版本4，仅匿名1/3楼追溯到合成身份及原楼；筛选链接Enter未导航，两图未目视，整卡不宣称完成。'),
    ],'证据：E01/E02；匿名最新事实为E09协调消息，未伪装成完整仓库存档回执。')
    ordinary(c,'本轮测试：日期、环境与证据层次',[
      ('12-03 · 真实交互层','Windows，Playwright MCP真实浏览器真实点击/键盘；HX隔离合成账号与库。覆盖阅读、数学输入、投稿/审核、附件、反馈与治理的具体路径；每条仍保留实例和版本限制。'),
      ('12-03 · 合成回归层','最新控制器76/76与实际草稿模块集成7/7由独立方在合成DOM复跑；source-model标点79/79独立复跑。图片修复独立定向103 passed / 94 deselected；恢复13/77为实施批结果，独立审查未复跑。'),
      ('版本与生命周期层','曾用18976旧进程＋热模板、18977当前代码独立变体；后续HX进程自行退出并重建，全新合成库。旧主题号与历史数据不可据编号并库，现场须再次核对加载版本与样本。'),
      ('制报层','本版仅整理既有回执，不重跑产品测试或服务。本机实际生成PDF并逐页渲染；文字/字体/几何/图像加载检查是技术验证，最终目视由主线完成。'),
    ])
    ordinary(c,'服务器、远端与恢复：保留否定事实',[
      ('服务器事实','已有node01历史部署/负载记录：100人90秒混合压测p95读224ms、登录468ms、回复178ms；6秒集中登录p95 9.67s。它们不是本版当前代码的服务器验收，本次未连服务器、未部署。'),
      ('GitHub与发布物','12-03只读GitHub仍HTTP 401，远端未对齐；脏工作树和大量未跟踪证据尚需整理。许可、wheel/sdist验证、预发布产物与持续运行依赖存在缺口，不能宣布生产就绪。'),
      ('恢复不等于安全回退','已有局部快照恢复与对账结果，不足以放行回退。rollback_ready=false：旧快照可能重新公开已撤内容，旧代码读取升级库存在泄露，风险尚未解决。'),
      ('放行前必须补齐','停写与跨库一致性、语义/权限/缓存对账、真实角色与恢复时限需在独立环境验收；演示备份或离线PDF不能替代这些条件。'),
    ],'证据：E01发布准备只读核查、E07回退边界、E08演练源；本版未实际操作回退。')
    ordinary(c,'未完成依赖：按卡保留，不用总数抹平',[
      ('阅读、内容与编辑','真实来源/内容许可、总体核验授权GUI、冲突证据裁决、完整双向无损、真实IME、真机和完整视觉均有未验边界。新闻与编辑当前截图缺口单列，旧图保留历史标签。'),
      ('身份、匿名与投递','真实校园身份、真实邮箱与持续投递仍待验；W8-04键盘发表与合成站务追溯读验已有阶段事实，筛选键盘导航未过、截图未目视，不销整卡。'),
      ('扩展功能的前置条件','W8-16～21涉及积分、IP、批量治理、签到、推广、娱乐。法务/隐私、双人复核、可恢复快照及学术内容隔离等护栏继续有效；可复用基础模块不等于功能已交付。'),
      ('编号与外部决定','原W01–W40、L184 W0–W7、W8-01–22分别维护；W3不等于W03，W21附件不等于W8-21娱乐。正式试用和发布须按原卡证据与负责人决定。'),
    ])
    ordinary(c,'七分钟讲解与断网备选',[
      ('0:00–1:30 · 价值与入口','用第2–4页说明学院价值、CC98社区入口与MSE数学阅读方向；指出合成演示和正式使用的区别。'),
      ('1:30–3:30 · 阅读路径A','首页/新闻 → 讨论原楼 → 问题档案 → 来源 → 原楼。用第5–7页及附录解释可回溯依据，避免把“待核验”讲成“已解决”。'),
      ('3:30–5:30 · 数学路径B','输入与公式预览 → 待审 → 批准公开 → 原楼/附件阅读；第8、10–12页配合回执讲述。当前服务版本不符时，不现场重建服务。'),
      ('5:30–7:00 · 边界与问答','第13–15页说明当前测试、服务器事实、HTTP401与rollback_ready=false。5分钟省去扩展功能，8分钟增加来源/卡片问答。'),
      ('断网或入口异常','本PDF、随包七类PNG和逐页渲染可离线打开；按页讲解既有回执。新闻/编辑图属历史、当前截图缺口与目视未过均明示；不在现场改动受保护服务。'),
    ],'正式演示绝对日期仍待指定。现场只展示已核对版本与已批准内容；本PDF不自动授权上线。')
    if c.getPageNumber()!=17:raise ValueError('Main report must be exactly 16 pages')


def build_appendix(c):
    widths=[66,125,180,113,145,128.89]
    for batch in range(math.ceil(len(ROWS)/3)):
        y=base(c,'六栏卡片矩阵 '+str(batch+1)+' / '+str(math.ceil(len(ROWS)/3)), '证据附录',True)
        table_rows=[[paragraph(x,10,'ink','CurrentHei') for x in HEADERS]]
        table_rows += [[paragraph(x,9) for x in row] for row in ROWS[batch*3:batch*3+3]]
        t=Table(table_rows,colWidths=widths,repeatRows=1)
        t.setStyle(TableStyle([
            ('VALIGN',(0,0),(-1,-1),'TOP'),('BACKGROUND',(0,0),(-1,0),COLORS['wash']),
            ('ROWBACKGROUNDS',(0,1),(-1,-1),[COLORS['white'],COLORS['bg']]),
            ('GRID',(0,0),(-1,-1),0.4,COLORS['rule']),
            ('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),
            ('TOPPADDING',(0,0),(-1,-1),9),('BOTTOMPADDING',(0,0),(-1,-1),9),
        ]))
        tw,th=t.wrap(sum(widths),y-72)
        if y-th<74:raise ValueError(f'Appendix overflow batch {batch+1}: bottom={y-th}')
        t.drawOn(c,42,y-th)
        LAYOUT.append({'page':c.getPageNumber(),'kind':'table','box':[42,y-th,tw,th]})
        draw_text(c,'E编号可在后附来源页和sources.json回查。计数为不同批次，不相加为一套总回归。',42,74,sum(widths),8.6,'muted')
        c.showPage()
    y=base(c,'证据来源与交付复现','来源附录',True)
    for code,title,rel,scope in SOURCES:
        text=f'{code} · {title}  |  {rel}\n{scope}'
        y=draw_text(c,text,42,y,landscape(A4)[0]-84,9.2)-7
    y=draw_text(c,'E09 · 12-03协调消息：W8-04键盘/筛选、合成站务追溯及两图指纹；W8-06图片主链与GUI缺口；W8-15恢复/资料边界。原意留sources.json；整卡及目视不概括批准。',42,y,landscape(A4)[0]-84,9.2)-10
    y=draw_text(c,'复现：zcode-python -I hx-presentation-current-20261203.py；默认读取随版截图副本与Windows SimHei/SimSun。可用--font-dir指定兼容字体目录；依赖版本见validation.json。无旧生成器导入、无产品测试、无网络或服务操作。',42,y,landscape(A4)[0]-84,9.2)-10
    draw_text(c,'交付：独立py/pdf与current-20261203素材目录；manifest.json核图源/哈希，sources.json核来源/历史保护指纹，validation.json核结果；renders逐页图供主线目视。实际渲染成功不等于视觉批准。',42,y,landscape(A4)[0]-84,9.2)
    c.showPage()


def register_fonts(font_dir):
    paths={'CurrentHei':font_dir/'simhei.ttf','CurrentSong':font_dir/'simsun.ttc'}
    for name,path in paths.items():
        if not path.exists():raise FileNotFoundError(str(path))
        pdfmetrics.registerFont(TTFont(name,str(path),subfontIndex=0))
    return paths


def validate(fonts,shots,protected):
    import importlib.metadata
    import pdfplumber
    import pypdfium2 as pdfium
    reader=PdfReader(str(OUTPUT)); expected=16+math.ceil(len(ROWS)/3)+1
    assert len(reader.pages)==expected
    pages=[]; extracted=[];embedded=set()
    for n,p in enumerate(reader.pages,1):
        text=p.extract_text() or '';assert len(text.strip())>100,(n,'insufficient text')
        assert '\ufffd' not in text,(n,'replacement character')
        extracted.append(text)
        for ref in p.get('/Resources',{}).get('/Font',{}).values():
            f=ref.get_object(); descriptor=f.get('/FontDescriptor')
            if descriptor and any(k in descriptor.get_object() for k in ['/FontFile','/FontFile2','/FontFile3']):embedded.add(str(f.get('/BaseFont')))
        pages.append({'page':n,'chars':len(text),'images':len(list(p.images)),
            'size_points':[float(p.mediabox.width),float(p.mediabox.height)]})
    all_text='\n'.join(extracted); compact=re.sub(r'\s+','',all_text)
    for word in ['2026-12-03','rollback_ready=false','HTTP401','W8-04','站务追溯','真实邮件','历史','CC98','MSE','MathLive','未完成','E09','七分钟']:
        assert re.sub(r'\s+','',word) in compact,word
    assert '自助找回/重置未实现' not in all_text
    assert any('SimHei' in f for f in embedded) and any('SimSun' in f for f in embedded)
    assert sum(x['images'] for x in pages)==sum(s['available'] for s in shots)
    glyphs={}; used={ord(x) for x in ''.join(TEXTS) if not x.isspace()}
    # Canvas furniture is fixed Chinese; include it for font coverage too.
    used.update(ord(x) for x in '数学研究平台独立当前版阶段报告证据附录事实截至合成验收与正式运行分开待主线目视复核0123456789 /·-' if not x.isspace())
    for name,p in fonts.items():
        f=FontToolsFont(str(p),fontNumber=0); cmap=f.getBestCmap();missing=[chr(x) for x in sorted(used) if x not in cmap]; f.close()
        assert not missing,(name,missing)
        glyphs[name]={'checked':len(used),'missing':missing,'file':str(p),'sha256':digest(p)}
    geometry=[]
    with pdfplumber.open(str(OUTPUT)) as pdf:
        for i,p in enumerate(pdf.pages,1):
            bad=[x for x in p.chars if x['x0'] < -1 or x['x1'] > p.width+1 or x['top'] < -1 or x['bottom'] > p.height+1]
            assert not bad,(i,'characters outside page',len(bad))
            geometry.append({'page':i,'out_of_page_chars':0})
    for obj in LAYOUT:
        x,y,w,h=obj['box'];pw,ph=A4 if obj['page']<=16 else landscape(A4)
        assert x>=41 and y>=57 and x+w<=pw-41 and y+h<=ph-57,obj
        if obj['kind']=='image':assert obj['ratio_error']<1e-9,obj
    overlaps=[]
    for i,obj in enumerate(LAYOUT):
        x,y,w,h=obj['box']
        for other in LAYOUT[i+1:]:
            if other['page']!=obj['page']:continue
            xx,yy,ww,hh=other['box']
            if min(x+w,xx+ww)-max(x,xx)>0.5 and min(y+h,yy+hh)-max(y,yy)>0.5:
                overlaps.append((obj['page'],obj['kind'],other['kind']))
    assert not overlaps,('Overlapping content blocks',overlaps)
    dest=ASSETS/'renders';dest.mkdir(exist_ok=True)
    renders=[];pdf=pdfium.PdfDocument(str(OUTPUT))
    for i in range(len(pdf)):
        page=pdf[i];bitmap=page.render(scale=1.6);im=bitmap.to_pil();p=dest/f'page-{i+1:02d}.png';im.save(p)
        with PILImage.open(p) as check:check.verify()
        renders.append({'page':i+1,'file':str(p.relative_to(ASSETS)),'width':im.width,'height':im.height,'bytes':p.stat().st_size,'sha256':digest(p)})
        bitmap.close();page.close()
    pdf.close()
    # In-memory composition, no extra source or intermediate PDF.
    for start in range(0,len(renders),6):
        batch=renders[start:start+6]; sheet=PILImage.new('RGB',(1050,3*510),'#dce5e8');d=ImageDraw.Draw(sheet)
        for j,item in enumerate(batch):
            with PILImage.open(ASSETS/item['file']) as im:
                tile=ImageOps.contain(im.convert('RGB'),(500,470))
                x=(j%2)*525+(525-tile.width)//2;y=(j//2)*510+27
                sheet.paste(tile,(x,y));d.text(((j%2)*525+15,(j//2)*510+8),f"PAGE {item['page']:02d}",fill='black')
        sheet.save(ASSETS/f'contact-{start+1:02d}-{start+len(batch):02d}.png')
    after={str(p):digest(p) for p in PROTECTED}
    assert after==protected,'Historical artifacts changed'
    versions={}
    for name in ['reportlab','pypdf','Pillow','fonttools','pdfplumber','pypdfium2']:
        versions[name]=importlib.metadata.version(name)
    result={'status':'TECHNICAL_PASS_VISUAL_PENDING','facts_as_of':DATE,'pdf':str(OUTPUT),
      'pdf_sha256':digest(OUTPUT),'pdf_bytes':OUTPUT.stat().st_size,'main_pages':16,
      'matrix_pages':math.ceil(len(ROWS)/3),'source_pages':1,'total_pages':expected,
      'screenshot_categories':len(SHOTS),'screenshots_available':sum(s['available'] for s in shots),
      'current_screenshot_gaps':['news','editor'],'rendered_pages':len(renders),'renders':renders,
      'pages':pages,'embedded_fonts':sorted(embedded),'font_coverage':glyphs,
      'geometry':geometry,'layout_blocks':len(LAYOUT),'overlapping_content_blocks':len(overlaps),'dependencies':versions,
      'source_sha256':digest(Path(__file__)),
      'visual_review':'PENDING_MAINLINE: model image input unsupported; no visual approval claimed',
      'product_tests':'NOT_RERUN: prior dated receipts only','services':'NOT_TOUCHED',
      'github':'Prior 12-03 read-only HTTP401; not retried by report generator',
      'server':'Current release/server not verified; historical node01 results date/environment scoped',
      'rollback_ready':False,'w804':'PARTIAL_GUI: keyboard submission and synthetic staff trace confirmed; filter Enter failed; visual pending; card not closed',
      'historical_artifacts_unchanged':True,'historical_sha256':protected}
    (ASSETS/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    (ASSETS/'layout.json').write_text(json.dumps(LAYOUT,ensure_ascii=False,indent=2),encoding='utf-8')
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--font-dir',type=Path,default=Path('C:/Windows/Fonts'))
    args=parser.parse_args()
    protected={str(p):digest(p) for p in PROTECTED}
    ASSETS.mkdir(parents=True,exist_ok=True)
    fonts=register_fonts(args.font_dir);shots=prep_shots()
    (ASSETS/'manifest.json').write_text(json.dumps({'facts_as_of':DATE,'screenshots':shots,
        'visual_review':'PENDING_MAINLINE','current_screenshot_gaps':['news','editor']},ensure_ascii=False,indent=2),encoding='utf-8')
    sources=[]
    for code,title,rel,scope in SOURCES:
        p=PROJECT/rel
        sources.append({'id':code,'title':title,'path':str(p),'scope':scope,'available':p.exists(),'sha256_at_build':digest(p) if p.exists() else None})
    for item in COORDINATOR_RECEIPT['screenshots']:
        p=Path(item['path'])
        item['available_at_build']=p.exists()
        item['sha256_at_build']=digest(p) if p.exists() else None
    (ASSETS/'sources.json').write_text(json.dumps({'facts_as_of':DATE,'sources':sources,
        'coordinator_receipt':COORDINATOR_RECEIPT,'historical_artifacts':protected,
        'note':'Hashes identify build-time files, not deployed code. Source ledgers may advance independently.'},ensure_ascii=False,indent=2),encoding='utf-8')
    c=canvas.Canvas(str(OUTPUT),pagesize=A4,invariant=1,pageCompression=1)
    c.setTitle('数学研究平台：2026-12-03独立当前版阶段展示与证据报告')
    c.setAuthor('数学研究平台项目组');c.setCreator('Independent ReportLab current report; no legacy generator import')
    c.setSubject('16页中文主报告、六栏矩阵、七类页面截图与明确历史/未验边界')
    build_main(c,shots);build_appendix(c);c.save()
    result=validate(fonts,shots,protected)
    print(json.dumps({k:result[k] for k in ['status','main_pages','matrix_pages','source_pages','total_pages','pdf_bytes','pdf_sha256','rendered_pages','historical_artifacts_unchanged','visual_review']},ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
