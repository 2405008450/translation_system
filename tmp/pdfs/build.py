from pathlib import Path
import ast,fitz,re,sys
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.pagesizes import A4
from PIL import Image
out=Path('output/pdf')
title='翻译项目管理一体化系统'
version,owner=(sys.argv[1:3] or ['V1.0','广州信实翻译服务有限公司'])
label=title+' '+version
for k,f in [('sym','seguisym.ttf'),('cn','msyh.ttc'),('bold','msyhbd.ttc'),('mono','consola.ttf'),('song','simsun.ttc')]:
 pm.registerFont(TTFont(k,'C:/Windows/Fonts/'+f))
W,H=A4
ink='#183248'; teal='#006864'; light='#557082'
def draw(x,y,t,size=10,font='cn',color=ink,right=False):
 w=pm.stringWidth(t,font,size)
 assert (x-w if right else W-x-w)>=22,(t,w)
 c.setFillColor(color);c.setFont(font,size)
 (c.drawRightString if right else c.drawString)(x,H-y,t)
def rule(y):
 c.setStrokeColor('#a7c5c7');c.line(34,H-y,W-34,H-y)
def begin(kind,num,total):
 global c,path
 if num==1:
  path=out/(title+'_'+kind+'.pdf')
  c=Canvas(str(path),pagesize=A4);c.setTitle(label+' '+kind);c.setAuthor(owner)
 draw(34,35,label,12,'bold');draw(W-34,35,kind,10,'bold',teal,True);rule(46);rule(795)
 if owner:draw(34,814,'著作权人　'+owner,9)
 draw(W-34,814,f'第 {num} 页 / 共 {total} 页',9,'cn',light,True)
def check(n,minimum):
 c.save()
 doc=fitz.open(path);assert len(doc)==n
 counts=[]
 for i,p in enumerate(doc):
  text=p.get_text()
  assert label in text and text.count(owner)==1 and '信实翻译项目管理一体化系统' not in text and doc.metadata['author']==owner and '�' not in text
  lines=[l for b in p.get_text('dict')['blocks'] for l in b['lines'] if 49<l['bbox'][1]<790]
  assert all(l['bbox'][2]<W-22 and l['bbox'][3]<795 for l in lines)
  if n==60:
   assert len([s for s in text.splitlines() if re.fullmatch(r'\d+',s.strip())])>=52
   blocks=[sp for l in lines for sp in l['spans'] if sp['origin'][1]>76]
   for k,(num,raw) in enumerate(expected[i]):
    line=''.join(sp['text'] for sp in blocks if abs(sp['origin'][1]-83-13.67*k)<.2)
    assert ''.join(line.split())==str(num)+''.join(raw.split()),(i,num,line,raw)
   count=len(expected[i])
  else:
   count=sum(1 for l in lines if l['spans'][0]['font'].find('Bold')<0 and abs(l['spans'][0]['size']-10.5)<.1)
  counts.append(count)
  pix=p.get_pixmap(matrix=fitz.Matrix(.9,.9))
  if i in [0,29,30,n-1]:pix.save('tmp/pdfs/'+str(n)+'-'+str(i)+'.png')
 print(n,counts)
 assert min(counts)>=minimum
pages={}
for n in ast.parse(Path('outputs/product-manual-20261103/build_manual.py').read_text('utf8')).body:
 if not isinstance(n,ast.Expr) or not isinstance(n.value,ast.Call):continue
 f=getattr(n.value.func,'id','')
 if f=='page':
  key=n.lineno;pages[key]=[ast.literal_eval(x) for x in n.value.args]
 if f=='steps':
  steps,note=map(ast.literal_eval,n.value.args);pages[key].extend(steps+[note])
pages[276-7][-1]='开启“显示修订”可查看增删痕迹，关闭后可连贯阅读校对版。'
pages[287]+= ['在项目文件列表勾选文件，点击“导出”，交付定稿时选择“目标文件稳定版”。','需要双语审阅时，按可用选项选择双语 Word、双语 Excel 或双语文本。','要追踪修改理由，可从“导出校对文件”选择 Excel 校对报告或 Word 校对修订版。','移交其他翻译工具时，可按支持情况导出 TMX 或 XLIFF，导入后核对语言对及句段数量。']
chapters=[
('建立项目与准备源文件',[
(340,'如果待指派人员未出现在名单中，先核对其账号状态及译者类型。'),
(213,'同名项目可结合截止日期和创建人区分，打开后再核对文件清单。'),
(220,'例如，只有一份待译原稿时选择翻译流程；有两份单语对照文件时选择对齐后校对。'),
(227,'上传后抽查正文、表格与页脚各一处，确认需要翻译的内容均已提取。'),
(326,'统计结果若有差异，先比对文件版本和选项，再使用相同范围重新统计。')]),
('配置语言资源与分配任务',[
(297,'遇到同一原文对应多种译法时，先核对产品型号和上下文，再选用符合项目要求的译法。'),
(304,'例如，可将产品部件的固定译名加入术语库，再用含该部件的句段验证提示。'),
(311,'规则中可写明计量单位的格式，并列举必须保留的产品代码和占位符。'),
(241,'拆分长文件时，核对相邻任务的首尾句段编号，避免遗漏或重复指派。'),
(347,'接收人无法看到任务时，先检查最新记录是否已将该阶段转交其他人员。')]),
('翻译、校对与质量检查',[
(248,'进入工作台后，先核对文件名和当前阶段，再从分配范围内的第一条待处理句段开始。'),
(255,'采用记忆库完全匹配的非空译文后，系统可自动保护该句段，阻止后续自动覆盖。'),
(262,'受保护的译文仍可手动编辑。如需重新执行自动处理，先核实原因并解除相应保护。'),
(269,'例如，文件共有三十六句，已完成校对二十二句，则仍有十四句需要检查其所处阶段。'),
(280,'例如，原文要求保留变量 {name} 时，核对译文中的花括号、大小写和变量数量。')]),
('跟踪进度与交付译文',[
(234,'如文件尚未完成，进入工作台按阶段筛选，查找待确认句段和未处理的问题。'),
(206,'排查单个项目的进度差异时，回到项目详情核对所含文件及阶段。'),
(333,'复查时按原步骤打开同一文件，确认问题消失后再更新处理记录。'),
(319,'检查转换后的首尾引号是否配对，并留意代码示例中必须保留的半角符号。'),
(287,'下载后用对应应用打开文件，抽查首尾段、表格、页眉页脚及换页位置，确认无误后交付。')])]
def wrap(s):
 if pm.stringWidth(s,'cn',10.5)>497:
  cuts=[i+1 for i,ch in enumerate(s) if ch in '。，、' and 10<i<len(s)-9 and max(pm.stringWidth(x,'cn',10.5) for x in (s[:i+1],s[i+1:]))<=497]
  if cuts:
   cut=min(cuts,key=lambda i:abs(i-len(s)*.56))
   yield s[:cut];yield s[cut:];return
 buf=''
 for ch in s:
  if pm.stringWidth(buf+ch,'cn',10.5)>497 and ch not in '。；，、）”！：':
   yield buf;buf=''
  buf+=ch
 if buf:yield buf
for i,(name,items) in enumerate(chapters,1):
 begin('用户操作手册',i,4)
 draw(34,78,'0'+str(i)+'    '+name,17,'bold')
 groups=[]
 for j,(k,extra) in enumerate(items,1):
  head,*body=pages[k]
  rows=[t for s in body+[extra] for t in wrap(s.replace('；','。').replace(' → ',' › '))]
  groups.append((str(i)+'.'+str(j)+'   '+head,rows))
 total=sum(len(rows) for _,rows in groups)
 print(total)
 step=665/(total+8)
 y=106
 for head,rows in groups:
  draw(34,y,head,11.5,'bold',teal);y+=step*1.22
  for row in rows:
   draw(45,y,row,10.5);y+=step
  y+=step*.38
 c.showPage()
check(4,30)
def src(name):
 return [(i,s.expandtabs(4).rstrip()) for i,s in enumerate(Path('app/services/'+name+'.py').read_text('utf8').splitlines(),1) if s.strip()]
def parts(s):
 return [('mono' if t.isascii() else 'sym' if t in '⟦⟧' else 'song',t) for t in re.findall(r'[\x00-\x7f]+|[^\x00-\x7f]+',s)]
expected=[]
for part,name in enumerate(['document_workspace','document_exporter']):
 data=src(name)
 data=data[:1560] if not part else data[-1560:]
 assert len(data)==1560
 for j in range(30):
  no=part*30+j+1
  begin('源程序',no,60)
  page=data[j*52:(j+1)*52]
  expected.append(page)
  draw(34,64,'app/services/'+name+'.py',9,'mono',teal)
  draw(W-34,64,('文档解析' if not part else '译文导出')+'    '+str(page[0][0])+' – '+str(page[-1][0]),9,'cn',teal,True)
  for k,(num,s) in enumerate(page):
   y=83+13.67*k
   draw(55,y,str(num),7.6,'mono',light,True)
   runs=parts(s)
   size=min(9,494/sum(pm.stringWidth(t,f,1) for f,t in runs))
   x=65
   for f,t in runs:
    draw(x,y,t,size,f,ink if not s.lstrip().startswith('#') else teal)
    x+=pm.stringWidth(t,f,size)
  c.showPage()
check(60,52)
