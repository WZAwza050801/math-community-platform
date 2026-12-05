# -*- coding: utf-8 -*-
"""Build the HX academy report locally; no network, service or repository mutation.
Usage: zcode-python -I hx-presentation.py
Dependencies: existing reportlab, pypdf, Pillow, fontTools, pypdfium2, pdfplumber.
All generated files stay beside this script in its four authorized HX targets.
"""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import sys
from xml.sax.saxutils import escape
from PIL import Image as PILImage
from fontTools.ttLib import TTFont as FontToolsFont
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, Table, TableStyle
from pypdf import PdfReader, PdfWriter

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / 'hx-presentation-assets'
OUTPUT = ROOT / 'hx-presentation.pdf'
EVIDENCE = ROOT / 'hx-evidence.md'
DEFAULT_SKILL = Path('C:/Users/31168/.zcode/cli/plugins/cache/zcode-plugins-official/pdf/0.2.11/skills/pdf')
SHOT_ROOT = Path('C:/Users/31168/.zcode/cli/artifacts/sess_d706a699-9b27-40ba-8146-95a591846599')
SHOTS = [
 ('call_4784f9e99aba4e58914c84df1385eb15-tool-result-26f356c1-1be1-4314-b03d-e8e78ee600b9.png', '5d21dfa10f71f72d52ff089bb904fdc80937f168de053727b5ba3a44b3cb1bcc'),
 ('call_c45036dfe8dc4766b258903981b4f872-tool-result-4e88a2cb-23f1-4ca8-b273-4e8026b5a3e0.png', '6171eea98b511e7ee97c7e07dd8af4195a201b92586ab2d9d2cc5f187cb45eb0'),
 ('call_12517dff495d4214b801ce3c711ae780-tool-result-1d9cdabb-e1eb-46c4-9954-2c50e547ceea.png', '546f33343d1faedabccccd7ef7ff91a32f71ed475f00d96d8b17715ffff362ff'),
]
# Actual palette.cascade output, minimal/reportlab, title 数学研究平台 学院阶段展示与证据报告.
PALETTE = {'bg':'#f5f5f5', 'section':'#ecebea', 'primary':'#4c4634', 'accent':'#552bd2', 'text':'#262523'}
C = {k: colors.HexColor(v) for k,v in PALETTE.items()}
FONT_DIR = Path('C:/Windows/Fonts')
FONT_PATHS = {'UniHei': FONT_DIR/'simhei.ttf', 'UniSong': FONT_DIR/'simsun.ttc'}
ALL_TEXT = []
LAYOUT = []
MAIN = []

# Six columns deliberately preserve the acceptance register's schema.
HEADERS = ['任务编号','完成条件','实际结果','验证环境','证据链接','剩余工作或外部条件']
ROWS = [
 ['W04 / W33','统一导航、模板和宽度切换可验证','导航5项、模板12组、样式28组；焦点7选择器静态覆盖；亮/暗切换及保存提示、system选中（DOM light，systemDark=false）','Windows HX；合成测试/实际DOM','E01、E03 · HX与外观补充交接','OS颜色变化事件、实际强制颜色、视觉及真机待验；不整体销卡'],
 ['W16 / W17 / W8-15','注册、登录、验证及恢复路径可用','账号13 passed / 1 warning；29.96s。自助找回/重置未实现','HX隔离账号回归','E01；E02 · acceptance.md 顶部HX记录','真实邮箱、真实身份未接；不能认定完整账户闭环'],
 ['W18 / W21 / W33；W3','即时预览、界面和数学边界正确','编辑器初测30 passed / 3 deselected，41.66s；界面12 passed / 1 warning，14.05s','HX修改后、resize修复前批次','E01 · HX编辑器与共享外壳回执','30+12未在resize修复后重跑；完整可视双向无损编辑未完成'],
 ['W18 / W33；W3','宽度往返时源码和预览均可恢复','新resize 9 passed / 7 deselected / 1 warning，9.32s（6 NodeVM＋3模板，无浏览器）\n新DOM往返74字符相同、焦点保持、桌面预览恢复且2math','新HX加载新JS后DOM；旧70字符失败为历史','E03 · 最终宽度草稿复验','74字符回复未发表；视觉、IME、原生键鼠未通过；30+12未重跑'],
 ['W18 / W21 / W8-03 / W8-08','源码保真、公式边界及块引用正确','新库117预览/发表DOM：semantic blockquote＋2math，代码$x$、金额$100、未知命令回退保留；引用块29 passed / 1 warning，5.84s及105 passed / 1 warning，43.10s','新库身份见正文；旧287字符/5公式为旧库','E03 · 新旧HX分层交接','两命令非单套134；DOM不等于视觉/原生输入通过'],
 ['W20 / W21；W3','回复发表、数学显示、引用回源及通知完整','旧椭圆曲线117：第2楼DOM引用2公式及首楼链接；第3楼2公式；通知1→DOM已读并打开第3楼→0','已停止旧HX的历史取证','E03 · 旧库回复与通知历史','原生Enter无效；旧楼层和通知不属于新库复用编号117'],
 ['W19 / W22','独立非惩罚性负反馈具备实现和验收','47项/83.26s及2项/6.77s；新DOM负反馈0→1且重复1，赞同0→1；换号状态独立且读者保留；撤回负反馈→0且重复0、赞同仍1，取消赞同→0','新HX网页DOM激活；非原生键鼠','E03 · 最终互动状态链路','视觉、IME、原生键鼠及真机未通过；不将整卡标完成'],
 ['W21 / W33','截图原件正确载入且保持比例','三图均为真实PNG；1280×720、345×945、1425×1656；哈希与复制一致','本地Pillow检查与PDF嵌入','E04 · assets/image-manifest.json','模型图像输入不可读；未完成逐页视觉检查；尺寸不等于视口'],
 ['W36','本机与远端版本对齐并核验环境','当前HEAD 30b220856c93ceb59cdc9891d2504756f2a4a133（协调2026-12-02复测）；bc145461为上一轮实测基线；L188并行提交不代表HX增量已提交；此前gh API为401 Bad credentials','本地HEAD由主协调git log -1复测','E03 · 最新HEAD与远端失败交接','远端对齐未完成，本轮不重试；服务器本轮未验证'],
 ['W32 / W36 / W38–W40','真实环境、授权和试用条件具备','当前报告仅提供阶段证据；无上线或生产就绪结论','未进行服务器/生产验证','E02；E03；E06 · 治理总纲','正式身份、内容授权、持续运行、完整跨端验收待完成'],
 ['W01–W40\nL184 W0–W7\nW8-01–W8-22','三套编号、历史回执和完成条件保持','三套卡保留；W3不等于W03；本报告不新建任务编号','只读台账、迭代与决策记录','E01；E05 · 决策修订；E07 · 进度总表','不以局部专项替代全卡完成，不用历史全站计数证明当前增量'],
 ['W37 / W38（相关）','离线说明和正式运行边界清楚','本PDF及三张截图可离线展示；HW/HS/HV与L188受保护，App暂停','本地文档生成；不操作服务','E03；E06；E08 · SESSION_LANES.md','离线材料不证明恢复或上线；正式演示绝对日期待填写'],
]
SOURCES = [
 ('E01','当前HX迭代记录','community-web/ITERATION_L184.md，顶部HX段与W3记录'),
 ('E02','六列验收表','community-web/docs/tuesday-demo/acceptance.md，顶部HX行'),
 ('E03','本轮协调交接','2026-12-02最终补充消息；旧HX已停止，新临时库复用117；新DOM、专项及限制均为协调交接事实，制报未重跑产品验证'),
 ('E04','截图及制报检查','hx-presentation-assets/image-manifest.json；validation.json；renders/'),
 ('E05','编号与产品方向','community-web/DECISION_AMENDMENT_2026-11-28.md；CC98与数学编辑决策'),
 ('E06','项目治理','PROJECT_GOVERNANCE.md；总纲仍为审议草案'),
 ('E07','三套卡状态语义','社区项目进度总表.md；完成须有证据，历史状态不替代本轮验收'),
 ('E08','会话写入边界','SESSION_LANES.md；四个HX报告输出目标，其他服务及并行工作受保护'),
]

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def prep_images():
    manifest = []
    for i,(name,expected) in enumerate(SHOTS,1):
        dest = ASSETS / ('screenshot-%02d.png' % i)
        src = SHOT_ROOT/name
        candidate = dest if dest.exists() else src
        with PILImage.open(candidate) as im:
            fmt,size,mode = im.format,im.size,im.mode
            im.verify()
        assert fmt == 'PNG', (candidate,fmt)
        assert sha(candidate) == expected, 'Screenshot hash mismatch'
        if not dest.exists():
            shutil.copyfile(src,dest)
        with PILImage.open(dest) as im:
            im.load()
        manifest.append({'id':i,'original_path':str(src),'copy':dest.name,'format':fmt,'width':size[0],'height':size[1], 'mode':mode,'bytes':dest.stat().st_size,'sha256':sha(dest),'source_sha256':expected})
    (ASSETS/'image-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    return manifest

def register_fonts():
    pdfmetrics.registerFont(TTFont('UniHei',str(FONT_PATHS['UniHei'])))
    pdfmetrics.registerFont(TTFont('UniSong',str(FONT_PATHS['UniSong']),subfontIndex=0))

def para(text,size=14.5,font='UniHei',color=None,leading=None):
    ALL_TEXT.append(text)
    style=ParagraphStyle('p',fontName=font,fontSize=size,leading=leading or size*1.6,textColor=color or C['text'],wordWrap='CJK',splitLongWords=True)
    return Paragraph(escape(text).replace('\n','<br/>'),style)

def draw_para(c,text,x,y,w,size=14.5,font='UniHei',gap=12):
    p=para(text,size,font)
    _,h=p.wrap(w,900)
    if y-h < 58:
        raise ValueError('Text overflow on page %s: %s bottom=%s'%(c.getPageNumber(),text[:35],y-h))
    p.drawOn(c,x,y-h)
    LAYOUT.append({'pdf_body_page':c.getPageNumber()+getattr(c,'hx_page_offset',0),'kind':'text','box':[x,y-h,w,h],'text':text})
    return y-h-gap

def base(c,title,number,tag='学院阶段展示 · HX'):
    w,h=c._pagesize
    c.setFillColor(C['bg']);c.rect(0,0,w,h,fill=1,stroke=0)
    c.setFillColor(C['accent']);c.rect(42,h-48,32,4,fill=1,stroke=0)
    c.setFont('UniHei',10);c.setFillColor(C['primary']);c.drawString(84,h-48,tag)
    y=draw_para(c,title,42,h-78,w-84,32,gap=23)
    c.setStrokeColor(C['primary']);c.setLineWidth(.35);c.line(42,47,w-42,47)
    c.setFont('UniHei',9);c.setFillColor(C['primary']);c.drawString(42,30,'资料截至 2026-12-02 · 阶段报告')
    c.drawRightString(w-42,30,str(number))
    c.bookmarkPage('body-%d'%number);c.addOutlineEntry(title,'body-%d'%number,level=0)
    MAIN.append(title)
    return y

def note(c,text,y):
    p=para(text,12)
    _,h=p.wrap(483,600)
    if y-h-20<58: raise ValueError('Note overflow')
    c.setFillColor(C['section']);c.roundRect(42,y-h-20,511,h+20,5,fill=1,stroke=0)
    return draw_para(c,text,56,y-10,483,12,gap=22)

def ordinary(c,n,title,lead,sections,closing):
    y=base(c,title,n)
    y=draw_para(c,lead,42,y,511,17,gap=22)
    for heading,text in sections:
        y=draw_para(c,heading,42,y,511,19,gap=6)
        y=draw_para(c,text,42,y,511,14.5,font='UniSong',gap=20)
    note(c,closing,y)
    c.showPage()

def screenshot_page(c,n,title,img,lead,points):
    y=base(c,title,n)
    y=draw_para(c,lead,42,y,511,14.5,gap=15)
    maxw,maxh=511,350
    scale=min(maxw/img['width'],maxh/img['height'])
    iw,ih=img['width']*scale,img['height']*scale
    x=42+(511-iw)/2
    c.drawImage(str(ASSETS/img['copy']),x,y-ih,width=iw,height=ih,preserveAspectRatio=True,mask='auto')
    LAYOUT.append({'pdf_body_page':c.getPageNumber(),'kind':'image','box':[x,y-ih,iw,ih],'source_size':[img['width'],img['height']],'ratio_error':abs(iw/ih-img['width']/img['height'])})
    y-=ih+12
    y=draw_para(c,'图%d · 原始PNG %d×%d；完整等比嵌入，可放大查看。'%(img['id'],img['width'],img['height']),42,y,511,11,gap=14)
    for text in points:
        y=draw_para(c,text,42,y,511,14,gap=12)
    note(c,'模型图像输入不可读。图片载入与渲染成功不等于目视确认；本图内容及整份报告逐页视觉检查未通过。',y)
    c.showPage()

def build_body(images):
    c=canvas.Canvas(str(ASSETS/'body.pdf'),pagesize=A4,invariant=1,pageCompression=1)
    ordinary(c,1,'阶段结论与学院价值',
      '已形成可展示的网页研究社区增量；进入学院试用仍需补齐真实接入与完整验收。',[
      ('服务教师与学生','把专题阅读、问题讨论、数学表达和站务治理放在同一条工作路径上，减少材料分散、公式难读和讨论难追踪带来的沟通成本。'),
      ('这次可以说明什么','用本地合成内容解释导航、账户提示、源码即时预览、窄屏切换和发表结果，并以测试回执说明已测范围。'),
      ('当前判断','本报告为阶段展示材料。服务器本轮未验证；远端版本未对齐；没有上线或生产就绪结论。')],
      '当前本地HEAD：30b220856c93ceb59cdc9891d2504756f2a4a133（主协调2026-12-02复测）。报告日期2026-12-02；正式演示绝对日期待填写。')
    ordinary(c,2,'产品方向与研究路径',
      '全站方向：CC98社区框架 + MSE数学阅读体验。',[
      ('社区组织','以栏目、专题、帖子与楼层组织交流，保留账户、通知、引用、收藏关注和站务处理的完整产品方向。'),
      ('数学阅读','围绕公式、长文和研究上下文组织内容；默认Markdown/LaTeX源码与即时预览，让作者能检查写作结果。'),
      ('研究闭环的目标','从专题进入问题，阅读相关推导，发表论证或补充，再通过楼层引用与通知继续讨论；真实问题和师生接入需逐项授权验收。')],
      '本页说明产品方向，不表示所有社区功能、真实内容导入或研究审校闭环已完成。来源：E01、E05、E07。')
    ordinary(c,3,'七分钟展示安排',
      '建议按以下顺序讲解；演示前由负责人填写实际日期并确认本地入口。',[
      ('0:00–1:30 · 价值与入口','用封面、阶段结论和产品方向说明目标；如本地入口可用，展示导航及专题入口。'),
      ('1:30–4:30 · 写作与阅读','讲解新库117的引用块与2处公式、74字符未发表草稿的宽度往返DOM复验。旧287字符、三楼及通知和三张截图仅作历史证据，不作为新库现场结果。'),
      ('4:30–6:00 · 账户与治理','说明找回能力缺口，以及独立负反馈、赞同、举报、风评各自用途。'),
      ('6:00–7:00 · 下一步','交代真实邮箱、身份、视觉、真机及服务器待验条件。5分钟版压缩截图停留；8分钟版增加证据附录问答。')],
      '本次制报未启动、重启或验证任何服务。现场若入口异常，直接切到PDF及原始截图，继续解释已记录证据。')
    ordinary(c,4,'导航与共同页面外壳',
      '共同外壳让教师和学生在不同栏目保持稳定的定位感。',[
      ('已有检查','导航5项、模板12组、合成样式28组已有回执，可用于解释共享页面结构的本轮进展。'),
      ('不同屏幕的阅读','桌面宽度≥960px采用分栏，窄屏在源码与预览之间切换。自动化与页面几何提供结构证据，视觉与操作体验仍须单独判断。'),
      ('外观与待验边界','强制颜色焦点7选择器静态覆盖；账号页亮/暗切换和保存提示经DOM观察。system已选中跟随系统，DOM为light、systemDark=false；OS变化事件与实际强制颜色未验。')],
      '对应W04/W33；本轮不改写共享台账。来源E01、E02；截图见后续三页。')
    ordinary(c,5,'账户入口与使用边界',
      '注册、登录、验证入口已有改进；账户恢复闭环尚未实现。',[
      ('自动化结果','账号回归13 passed / 1 warning，用时29.96秒。回执中的warning为Starlette/httpx弃用提示，不应当成零警告结果。'),
      ('教师需要知道的限制','自助找回/重置未实现；真实邮箱和真实身份尚未接入。演示中的合成账号不代表学院师生身份验证已完成。'),
      ('下一步完成条件','补齐找回流程与失败恢复，接入经确认的邮箱和身份方式，再验收限频、说明文字、键盘操作及真实设备。')],
      'W16/W17/W8-15保持各自原卡条件；当前不能把完整账户能力标为完成。来源E01、E02。')
    ordinary(c,6,'数学编辑与即时预览',
      '默认使用Markdown/LaTeX源码即时预览，帮助作者同时检查文字与数学表达。',[
      ('交互方式','宽度≥960px桌面分栏；窄屏切换源码/预览。完整可视双向无损编辑仍未完成，不作为本阶段承诺。'),
      ('已记录测试','编辑器初测30 passed / 3 deselected，41.66秒；界面/模板12 passed / 1 warning，14.05秒。'),
      ('宽度往返 · 新旧分层','旧70字符扩窗预览隐藏为先前缺口；早期4 passed / 6 deselected，11.65秒。新resize 9 passed / 7 deselected / 1 warning，9.32秒。\n范围为6 NodeVM＋3模板，无浏览器；新JS后实际DOM往返1440→390→1440：74字符逐字相同、焦点始终textarea；390隐藏预览，1440立即可见，后续2math。')],
      '草稿未发表，状态“预览仅供核对，尚未发表。”。DOM复验通过；视觉、IME、原生键鼠未通过。此前30+12未重跑。来源E03。')
    screenshot_page(c,7,'现场截图原件（一）',images[0],
      '这张旧历史截图保持原件，不作为新HX证据。图像格式、尺寸和字节哈希已核对。浏览器视口不由图像尺寸推断。',[
      '关联说明：本轮共有导航、模板与编辑器回执。截图本身不能证明所有交互成功，也不能替代其测试范围。',
      '查看时可放大原始图片；无网络时继续使用本页说明阶段进展。'])
    screenshot_page(c,8,'现场截图原件（二）',images[1],
      '旧历史窄长截图完整等比放入，不裁剪，不作为新HX证据；原件像素宽345不等于操作视口宽度。',[
      '旧操作回执记录390视口、287字符保留与发表；这些属于已停止的旧HX，不由本图外观推断。',
      '原始截图随报告一同交付，离线可独立放大阅读。'])
    screenshot_page(c,9,'现场截图原件（三）',images[2],
      '保留第三张旧历史截图原件，不作为新HX证据；供讲解放大查阅，不补写未看清的控件、文字或状态。',[
      '新旧主题分环境取证，公式与源码边界见下一页。本图不证明新库117状态。',
      '本图按比例缩放，原始像素及哈希记录在随附证据材料。'])
    ordinary(c,10,'发表与引用的实际证据',
      '编号117被新临时库复用，须按环境、标题及首楼时间识别，不能混写旧楼层。',[
      ('新HX · 身份与DOM','旧HX进程已停止。\n新库主题117为《【HX合成续验】群的秩、引用与阅读反馈》。\n首楼2026-12-02 02:52:49 UTC。预览与发表页DOM均有semantic blockquote＋2math；代码$x$、金额$100、未知命令源码回退保留。'),
      ('旧HX · 独立历史','旧椭圆曲线117：287字符保留、主帖5公式；第2楼DOM引用2公式及回首楼链接，第3楼跨账号2公式。作者通知1→未读→DOM已读并打开第3楼→0。原生Enter无效；旧链接不作新库历史。'),
      ('引用块 · 定向回归','两文件代码及定向回归完成：test_editor_formatting.py 29 passed / 1 warning，5.84秒；六关联文件105 passed / 1 warning，43.10秒。两命令非单套134。新DOM已加载parser，不扩大为视觉或原生键鼠通过。')],
      '三张截图均为旧历史资产。宽度专项74字符回复保持草稿，未发表，不能计入新库楼层。来源E01、E03。')
    ordinary(c,11,'互动治理的四种用途',
      '不同互动表达不同意图，应保持清楚、独立的处理边界。',[
      ('赞同与非惩罚性负反馈','赞同表达认可；独立负反馈表达不同意见或阅读感受。负反馈独立于赞同，不等同违规或处罚。'),
      ('举报与风评','举报进入站务受理和核查流程；风评涉及治理记录和规则。不能把一次负反馈直接转换成举报或风评分变化。'),
      ('本轮负反馈状态','47项专项83.26秒及2项6.77秒。新库DOM：负反馈0→1、重复1；赞同0→1且负反馈1。切作者公共计数各1、本人均未提交；切回读者状态均保留。撤回负反馈→0、重复0，赞同仍1；取消赞同→0。')],
      '路径/discussions/117?postNumber=1#post-1属于新库。仅网页DOM激活；视觉、IME、原生键鼠及真机未通过，不将整卡标完成。来源E03。')
    ordinary(c,12,'证据如何支持阶段判断',
      '完成程度取决于对应完成条件和证据层次，测试数量不能替代使用场景。',[
      ('自动测试与实际页面','专项结果证明其覆盖断言；页面操作证明当时特定环境中的路径。两类证据均需保留环境、时间和未覆盖项。'),
      ('图片与人工视觉','PNG载入、PDF嵌入及逐页渲染可检查文件技术完整性。模型图像输入不可读，完整图像和逐页视觉验收未通过。'),
      ('历史与当前','旧v6/v53及历史全站结果不代表当前HX。4273cc3仅为早期取证基线。\n上一轮实测基线：bc1454612d80ee1e00a263c184046ca85f0c796e。\n当前HEAD：30b220856c93ceb59cdc9891d2504756f2a4a133（主协调2026-12-02复测）。L188并行提交不代表HX增量已提交；HEAD不能完整标识工作树。')],
      '六列证据附录列出任务编号、完成条件、实际结果、验证环境、证据链接与剩余工作。来源E01–E08。')
    ordinary(c,13,'任务编号与协作边界',
      '保持既有任务体系，阶段进展逐项落回原卡与原证据。',[
      ('三套卡并存','W01–W40是网站总卡；L184 W0–W7是迭代批次；W8-01–W8-22是扩展批次。W3不等于W03，不能互换或合并销卡。'),
      ('版本与运行状态','此前只读gh API返回401 Bad credentials，远端对齐未完成，本轮不重试。制报未commit、push或部署；新HEAD的L188并行提交不代表HX增量已提交。'),
      ('受保护范围','HW/HS/HV服务与L188保持保护；App暂停。本报告未访问L188数据，未启动或改动任何服务，也未据历史服务记录判断本轮状态。')],
      '总纲仍为审议草案；仓库与权限安排由负责人决定。来源E01、E03、E06、E08。')
    ordinary(c,14,'进入试用前的验收顺序',
      '先让写作路径稳定，再接入真实身份和内容，最后评估正式运行条件。',[
      ('第一步 · 本地体验收口','新74字符草稿宽度DOM复验及新库引用块DOM已通过；旧70字符失败保留历史。补验30+12相关组合、原生通知和鼠标键盘、中文输入法、数学复制、真机及逐页视觉；完整可视双向无损编辑仍未完成。'),
      ('第二步 · 真实接入','完成账户恢复及真实邮箱/身份验证，逐条确认首批数学内容授权。负反馈独立计数、换号保留和双向取消已有DOM证据；原生输入、视觉和真机验收仍待完成。'),
      ('第三步 · 运行条件','核对远端和部署版本，补验服务器、持续运行、权限变化、恢复与交班，再由负责人决定封闭试用及后续发布窗口。')],
      '这些是待完成条件，不是本轮已实施动作。服务器本轮未验证，不给上线结论。对应W31/W32/W36–W40及各原卡。')
    ordinary(c,15,'现场离线回退与问答',
      '即使本地入口不可用，也可用这一份PDF完成5–8分钟阶段说明。',[
      ('回退动作','直接打开本PDF，按“阶段结论—产品方向—截图—发表证据—下一步”讲解；需要细看时打开随附三张PNG原件。'),
      ('常见问题的回答','能否立即全院使用：真实接入和运行条件待验。能否像文档软件完全可视编辑：完整双向无损编辑未完成。负反馈是否扣风评：与举报和风评分离。'),
      ('交接给审阅者','重点审阅表达是否准确、可展示路径是否足够、试用前的完成条件是否明确。技术细节可查后续六列证据附录与随附证据文件。')],
      '演示绝对日期：待负责人填写。PDF及截图可离线查看；本轮文件检查与渲染不构成产品GUI或逐页视觉验收。')
    c.save()


def build_appendix():
    path=ASSETS/'appendix.pdf'
    c=canvas.Canvas(str(path),pagesize=landscape(A4),invariant=1,pageCompression=1)
    c.hx_page_offset=15
    widths=[75,112,172,98,125,173]
    aw=sum(widths)
    assert aw <= landscape(A4)[0]-84
    for batch in range(4):
        number=16+batch
        y=base(c,'六列证据附录 %s'%chr(65+batch),number,'证据附录 · 按原卡追溯')
        y=draw_para(c,'仅归纳本轮相关证据，不替代原任务卡完成条件；E编号的来源定位见随附hx-evidence.md。',42,y,aw,12,gap=14)
        rows=ROWS[batch*3:batch*3+3]
        data=[[para(x,11) for x in HEADERS]]+[[para(x,10.5,leading=15.7) for x in r] for r in rows]
        t=Table(data,colWidths=widths,repeatRows=1,hAlign='LEFT')
        t.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),('BACKGROUND',(0,0),(-1,0),C['section']),('ROWBACKGROUNDS',(0,1),(-1,-1),[C['bg'],C['section']]),('GRID',(0,0),(-1,-1),.35,C['primary']),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),8),('BOTTOMPADDING',(0,0),(-1,-1),8)]))
        _,h=t.wrap(aw,y-60)
        if y-h<60: raise ValueError('Appendix table overflow: '+str(batch))
        t.drawOn(c,42,y-h)
        LAYOUT.append({'pdf_body_page':number,'kind':'table','box':[42,y-h,aw,h],'rows':len(data),'columns':6})
        c.showPage()
    c.save()


def build_cover(skill_dir):
    helper=ASSETS/'cover_render.py'
    if not helper.exists(): shutil.copyfile(skill_dir/'scripts/cover_render.py',helper)
    spec=importlib.util.spec_from_file_location('hx_cover_renderer',helper)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    content={'kicker':'学院阶段展示与证据报告', 'hero':'数学研究平台\n阶段进展', 'summary':'CC98社区框架 + MSE数学阅读\n本地增量、实际操作与下一步验收', 'meta':'资料截至 2026-12-02\n面向学院书记与教师 · 建议展示5–8分钟\n正式演示绝对日期待填写', 'footer':'阶段材料 · 服务器本轮未验证', 'word':'MATH'}
    ALL_TEXT.extend(content.values())
    mod.render_cover('03',content,str(ASSETS/'cover.pdf'),palette={'primary':PALETTE['primary'],'secondary':PALETTE['accent'],'text':PALETTE['text'],'muted':PALETTE['primary'],'bg':PALETTE['bg']}, fonts={'sans':'UniHei','serif':'UniSong','kai':'UniSong','latin':'UniHei'})


def check_glyphs():
    used={ord(x) for x in '\n'.join(ALL_TEXT) if not x.isspace()}
    results={}
    for name,path in FONT_PATHS.items():
        font=FontToolsFont(str(path),fontNumber=0)
        cmap=font.getBestCmap()
        missing=sorted(chr(cp) for cp in used if cp not in cmap)
        results[name]={'missing':missing,'checked_characters':len(used)}
        font.close()
        assert not missing,(name,missing)
    return results


def merge_pdf():
    writer=PdfWriter()
    for name in ['cover.pdf','body.pdf','appendix.pdf']:
        writer.append(str(ASSETS/name),import_outline=True)
    writer.add_metadata({'/Title':'数学研究平台：学院阶段展示与证据报告','/Author':'数学研究平台项目组','/Creator':'HX ReportLab reproducible generator','/Subject':'2026-12-02本地增量证据、阶段展示与未完成验收条件'})
    writer.add_outline_item('封面',0)
    # PDF labels: hidden cover, Arabic body starts at 1 and continues in appendix.
    try:
        from pypdf.constants import PageLabelStyle
        writer.set_page_label(0,0,prefix='封面')
        writer.set_page_label(1,19,style=PageLabelStyle.DECIMAL,start=1)
    except ImportError:
        pass
    with OUTPUT.open('wb') as f: writer.write(f)


def validate(images,glyphs,render=True):
    import pdfplumber
    import pypdfium2 as pdfium
    reader=PdfReader(str(OUTPUT))
    assert len(reader.pages)==20, len(reader.pages)
    pages=[]
    combined=''
    embedded_fonts=set()
    for i,page in enumerate(reader.pages):
        text=page.extract_text() or ''
        combined+=text
        assert len(text.strip())>60,(i+1,'blank or insufficient text')
        for ref in page.get('/Resources',{}).get('/Font',{}).values():
            f=ref.get_object();desc=f.get('/FontDescriptor')
            if desc:
                fd=desc.get_object()
                if any(k in fd for k in ['/FontFile','/FontFile2','/FontFile3']):embedded_fonts.add(str(f.get('/BaseFont')))
        count=len(list(page.images))
        pages.append({'physical_page':i+1,'text_characters':len(text),'images':count,'size_points':[float(page.mediabox.width),float(page.mediabox.height)]})
    expected=['30b220856c93ceb59cdc9891d2504756f2a4a133','bc1454612d80ee1e00a263c184046ca85f0c796e','上一轮实测基线','L188并行提交不代表HX增量已提交','W19 / W22','4273cc3仅为早期取证基线','服务器本轮未验证','模型图像输入不可读','287','47','29.96','41.66','14.05','11.65','83.26','6.77','5.84','43.10','1440→390→1440','旧70字符','74字符','9 passed / 7 deselected / 1 warning','9.32','6 NodeVM＋3模板','无浏览器','【HX合成续验】群的秩、引用与阅读反馈','2026-12-02 02:52:49 UTC','semantic blockquote＋2math','切回读者状态均保留','取消赞同→0','/discussions/117?postNumber=1#post-1','预览仅供核对，尚未发表。','焦点始终textarea','第3楼','两命令非单套134','W3不等于W03','自助找回','负反馈']
    stale=['W20相关','当前本地HEAD为bc145461','Windows当前HEAD bc145461','旧HX将重启','旧HX即将重启','GUI尚未加载新parser','最终交接和重启后HX实际GUI验证仍待完成','扩窗预览缺口正诊断']
    compact=re.sub(r'\s+','',combined)
    for needle in expected: assert re.sub(r'\s+','',needle) in compact,needle
    for needle in stale: assert re.sub(r'\s+','',needle) not in compact,('stale evidence',needle)
    assert '\ufffd' not in combined,'Replacement glyph in extracted text'
    assert any('SimHei' in f for f in embedded_fonts) and any('SimSun' in f for f in embedded_fonts),embedded_fonts
    assert sum(p['images'] for p in pages)>=3
    geometric=[]
    with pdfplumber.open(str(OUTPUT)) as doc:
        for n,page in enumerate(doc.pages,1):
            bad=[x for x in page.chars if x['x0'] < -1 or x['x1']>page.width+1 or x['top'] < -1 or x['bottom']>page.height+1]
            assert not bad,('out-of-page characters',n,len(bad))
            punctuation_bad=[ln['text'] for ln in page.extract_text_lines() if ln['text'].strip()[:1] in set('。、，；：！？）】》」』')]
            assert not punctuation_bad,('forbidden line-start punctuation',n,punctuation_bad)
            # Ignore footer and top strap. This is geometric fill, not a visual verdict.
            chars=[x for x in page.chars if x['top']>65 and x['bottom']<page.height-52]
            bottom=max([x['bottom'] for x in chars],default=0)
            images_on=[x for x in page.images if x['top']>65]
            bottom=max([bottom]+[x['bottom'] for x in images_on])
            geometric.append({'page':n,'content_depth_ratio':round(max(0,bottom-65)/(page.height-117),3),'out_of_page_characters':0})
    assert geometric[-1]['content_depth_ratio']>=.4,geometric[-1]
    for box in LAYOUT:
        x,y,w,h=box['box']
        width,height=A4 if box['pdf_body_page']<=15 else landscape(A4)
        assert x>=41 and x+w<=width-41 and y>=57 and y+h<=height-60,box
        if box['kind']=='image':assert box['ratio_error']<1e-9
    renders=[]
    if render:
        dest=ASSETS/'renders';dest.mkdir(exist_ok=True)
        doc=pdfium.PdfDocument(str(OUTPUT))
        for i in range(len(doc)):
            page=doc[i];bitmap=page.render(scale=1.35);im=bitmap.to_pil()
            output=dest/('page-%02d.png'%(i+1));im.save(output)
            with PILImage.open(output) as check:check.verify()
            renders.append({'page':i+1,'file':str(output.relative_to(ASSETS)),'width':im.width,'height':im.height,'bytes':output.stat().st_size})
            bitmap.close();page.close()
        doc.close()
    result={'status':'PASS_WITH_VISUAL_LIMITATION','main_pages_including_cover':16,'appendix_pages':4,'total_pages':20,'pdf_bytes':OUTPUT.stat().st_size,'pdf_sha256':sha(OUTPUT),'metadata':dict(reader.metadata),'embedded_fonts':sorted(embedded_fonts),'font_coverage':glyphs,'screenshots':images,'pages':pages,'layout_block_count':len(LAYOUT),'geometry':geometric,'rendered_pages':len(renders),'renders':renders,'visual_review':'NOT_PASSED: model image input unreadable; no page-by-page visual acceptance','product_gui':'Not rerun during report generation; only prior evidence summarized','qa_script':'pdf_qa.py requires unavailable fitz/PyMuPDF; alternative checks performed; see pdf-qa.log'}
    (ASSETS/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    (ASSETS/'layout.json').write_text(json.dumps(LAYOUT,ensure_ascii=False,indent=2),encoding='utf-8')
    return result


def write_evidence(result):
    lines=['# HX学院阶段展示报告证据说明','', '资料截至2026-12-02；正式演示绝对日期待负责人填写。当前Windows本地HEAD为30b220856c93ceb59cdc9891d2504756f2a4a133（主协调2026-12-02以git log -1复测）；bc1454612d80ee1e00a263c184046ca85f0c796e为上一轮实测基线，4273cc3仅为早期取证基线，均不作为当前版本。L188并行提交不代表HX增量已提交。本轮只制作文件，未运行产品测试、服务或服务器检查，未commit、push或部署。','', '## 交付与复现','', '- 主报告16页（含封面），六列证据附录4页，共20页。封面不显示页码，正文从1开始，附录连续。主报告A4竖向，证据表A4横向。','- 本报告采用本机已安装的ReportLab、pypdf、Pillow、fontTools、pdfplumber、pypdfium2；未安装依赖。中文字体为本机SimHei/SimSun，注册为UniHei/UniSong并嵌入PDF。','- 封面使用PDF技能模板03；副本位于assets/cover_render.py，保留原始代码说明。颜色来自本轮palette.cascade实际输出。','', '```bash', 'zcode-python -I "D:/数学研究平台开发/community-web/docs/tuesday-demo/hx-presentation.py"', '```','', '可选参数：`--skill-dir`仅在assets尚无cover_render.py时指定技能根目录；`--skip-render`跳过逐页图片生成，正式交付使用默认完整渲染。若原始会话截图路径不可用，可直接使用随交付assets内经过哈希验证的三张PNG重新构建。字体默认读取C:/Windows/Fonts；字体文件不随包分发。','', '## 本地制报检查结果','', '```json',json.dumps({k:result[k] for k in ['status','main_pages_including_cover','appendix_pages','total_pages','pdf_bytes','pdf_sha256','embedded_fonts','rendered_pages','visual_review']},ensure_ascii=False,indent=2),'```','', '- 页面数量、非空可选文本、中文关键词、元数据、两种字体嵌入、所有实际文本字形覆盖、图片加载、图像比例、文字/图片几何边界与末页内容深度通过。','- pypdfium2逐页渲染20页，输出均可被Pillow载入。渲染与几何检查不能替代目视审阅。','- 技能pdf_qa.py已实际调用，退出码1，缺少pymupdf和fitz；未安装依赖。已采用pypdf/pdfplumber/pypdfium2替代结构、文字、字形、边界、图片和渲染检查；完整输出见validation.json及pdf-qa.log。','- 模型图像输入不可读；三张旧截图未获得可读图像输入，逐页视觉检查未通过。制报过程未另行运行产品GUI、输入法、真实设备或服务器验收；新增DOM事实来自E03协调交接。','', '## 证据来源与层次','']
    for code,title,location in SOURCES:lines.append('- **%s · %s**：%s。'%(code,title,location))
    lines += ['', 'E03为本轮协调消息，不伪装成仓库已存回执，制报不重跑产品验证。旧HX进程已停止，旧椭圆曲线117的287字符、5公式、第2/3楼和通知均为独立历史。新临时库复用117，主题为《【HX合成续验】群的秩、引用与阅读反馈》，首楼2026-12-02 02:52:49 UTC；不能按编号把旧楼层、旧链接或截图归入新库。E01/E02/E05–E08均为只读来源。历史v6/v53及旧全站结果不用于证明当前HX增量。','', '## 六列证据表','', '| '+' | '.join(HEADERS)+' |','|'+'|'.join(['---']*6)+'|']
    for row in ROWS:lines.append('| '+' | '.join(x.replace('|','\\|').replace('\n','<br>') for x in row)+' |')
    lines += ['', '## 截图原件核验','', '| 原件 | 真实格式与尺寸 | 字节 | SHA-256 |','|---|---|---:|---|']
    for img in result['screenshots']:lines.append('| %s | %s %s×%s %s | %s | `%s` |'%(img['copy'],img['format'],img['width'],img['height'],img['mode'],img['bytes'],img['sha256']))
    lines += ['', '完整原路径与源/副本哈希见assets/image-manifest.json。三张均为旧历史资产，不是新库主题或新宽度草稿截图；保持原文件与哈希。先以Pillow验证实际PNG编码再复制，副本哈希与源一致。截图原始尺寸不用于推断浏览器视口或控件内容；新扩窗截图的模型图像输入仍被省略，不能升级视觉结论。','', '## 5–8分钟演示及离线回退','', '建议7分钟：价值与入口1.5分钟；新库引用块、74字符未发表草稿的宽度DOM证据及旧历史分层3分钟；账户与治理1.5分钟；待验条件1分钟。5分钟压缩旧截图停留，8分钟增加附录问答。入口异常时直接使用PDF及原始截图继续说明，不在现场启动或改动受保护服务。','', '## 最终补充事实与保留的未完成项','', '- 早期resize为4 passed / 6 deselected，11.65s；旧70字符1440→390→1440源码保留但扩窗预览隐藏，是先前缺口。C新resize为9 passed / 7 deselected / 1 warning，9.32s，含6 NodeVM与3模板，无浏览器覆盖，不混作旧4项结果。','- 新回复页加载新JS后实际DOM复验1440→390→1440：74字符源码逐字相同、focus始终textarea；390隐藏预览，1440立即预览可见，后续preview有2math，状态“预览仅供核对，尚未发表。”。这条宽度专项回复未发表，保持草稿；新74字符DOM复验通过，不写成旧70字符。此前30+12相关组合未重跑。','- 引用块两文件代码及定向回归完成：test_editor_formatting.py为29 passed / 1 warning，5.84s；六关联文件为105 passed / 1 warning，43.10s。两命令非单套134。新库预览与发表页实际DOM均有semantic blockquote＋2math，代码$x$、金额$100、未知命令源码回退保留。','- 旧HX进程已停止。旧椭圆曲线主题117的287字符、5公式、第2楼引用和读者第3楼（各2公式）、通知1→未读条目→DOM标为已读并打开第3楼→0均只属旧库；原生Enter无效，仅DOM激活链路，不记录原生键盘/鼠标通过。旧链接不得附会到新库。','- 新临时库主题117为《【HX合成续验】群的秩、引用与阅读反馈》，首楼2026-12-02 02:52:49 UTC。编号复用，不能与旧椭圆曲线三楼或通知历史混写；三张截图仍是旧历史资产。','- 新库负反馈网页DOM激活0→1、重复保持1；赞同0→1时负反馈仍1。切作者公共计数各1、本人负反馈false/赞同false；切回读者本人状态均保留。撤回负反馈→0、赞同仍1；重复撤回仍0；取消赞同→0。URL为/discussions/117?postNumber=1#post-1。47项/83.26s及2项/6.77s为专项测试；DOM链路不等于整卡完成。','- 新旧DOM证据均不扩大为实际视觉、IME、原生鼠标键盘或真机通过；完整可视双向无损编辑、原生通知操作仍待验。鼠标点击超时未以DOM路径销项。','- 自助找回/重置未实现；真实邮箱、身份、内容批准、输入法、真机、无障碍和完整视觉待验。','- 之前gh只读API为401 Bad credentials，远端对齐未完成；本轮未重试。服务器本轮未验证，没有上线结论。','- 保留W01–W40、L184 W0–W7、W8-01–W8-22三套卡；W3不等于W03。','- HW/HS/HV和L188受保护；App暂停；未取L188数据。','- 四授权目标之外不写入，未改四台账、产品代码、其他PDF或project-showcase-20261202/。','']
    EVIDENCE.write_text('\n'.join(lines),encoding='utf-8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--skill-dir',type=Path,default=DEFAULT_SKILL)
    parser.add_argument('--skip-render',action='store_true')
    args=parser.parse_args()
    ASSETS.mkdir(exist_ok=True)
    images=prep_images();register_fonts();build_cover(args.skill_dir);build_body(images);build_appendix()
    glyphs=check_glyphs();merge_pdf();result=validate(images,glyphs,render=not args.skip_render);write_evidence(result)
    print(json.dumps({k:result[k] for k in ['status','main_pages_including_cover','appendix_pages','total_pages','pdf_bytes','rendered_pages','pdf_sha256','visual_review']},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
