"""YouTube owner reports and public topic research. Nothing here writes account data to disk."""
import math, random, re, threading
from datetime import datetime, timezone
from urllib.parse import urlencode
from PySide6.QtCore import Qt,QUrl,QPointF,QRectF,Signal
from PySide6.QtGui import QPainter,QPainterPath,QLinearGradient,QFont,QPen,QDesktopServices
from PySide6.QtWidgets import *
from style import *
from channel import Channel
import trends

REGIONS={'United States':'US','Canada':'CA','United Kingdom':'GB','Australia':'AU','India':'IN','Japan':'JP',
         'Brazil':'BR','France':'FR','Germany':'DE','Mexico':'MX','Spain':'ES','Italy':'IT','South Africa':'ZA','South Korea':'KR'}
RANGES={'Near 12 hours':(11.5,12.05),'10 to 12 hours':(10,12.05),'8 to 12 hours':(8,12.05),'1 to 12 hours':(1,12.05)}
STARTERS='fireplace ambience, rain sounds, sleep music'
def fmt(v):
    if v is None:return '—'
    return f'{v:,.0f}' if v>=10 or v==int(v) else f'{v:,.1f}'
def note_label(text):
    label_=label(text,'hint');label_.setTextFormat(Qt.PlainText);label_.setWordWrap(True)
    return label_
def parsed_topics(text):
    parts=[v.strip() for v in re.split(r'[,\n]',text) if v.strip()]
    return list({x.casefold():x for x in parts}.values())
def difference(v):
    if v is None:return '—'
    return f'{v:+,.1f}%'
def watch_url(item):
    if not item or not re.fullmatch(r'[A-Za-z0-9_-]{11}',item['id']):return
    QDesktopServices.openUrl(QUrl('https://www.youtube.com/watch?v='+item['id']))

class Cell(QTableWidgetItem):
    def __lt__(self,other):
        a=self.data(Qt.UserRole+1);b=other.data(Qt.UserRole+1)
        if a is None or b is None:return a is None and b is not None
        return a<b

class Table(QTableWidget):
    def __init__(self,columns):
        super().__init__(0,len(columns))
        self.columns=columns
        self.hint='No results to show yet.'
        self.setHorizontalHeaderLabels([k[0] for k in columns])
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.verticalHeader().hide();self.verticalHeader().setDefaultSectionSize(34)
        self.setShowGrid(False)
        self.setAlternatingRowColors(True)
        self.setStyleSheet('QTableWidget{background:#17191d;alternate-background-color:#1e2024;border:none;}QHeaderView::section{background:#282a2e;padding:6px;border:0;color:#bfc4ce;font-size:12px;}QTableWidget::item{padding:3px 7px;}QTableWidget::item:selected{background:#3b3127;color:#f2d1a8;}')
        for i,col in enumerate(columns):
            self.horizontalHeader().setSectionResizeMode(i,QHeaderView.Stretch if col[1]==0 else QHeaderView.Interactive)
            if col[1]:self.setColumnWidth(i,col[1])
        self.horizontalHeader().setMinimumSectionSize(64)
        self.horizontalHeader().setDefaultAlignment(Qt.AlignLeft|Qt.AlignVCenter)
        self.setMinimumHeight(98)
    def paintEvent(self,event):
        super().paintEvent(event)
        if not self.rowCount():
            painter=QPainter(self.viewport())
            painter.setPen(QColor('#999fac'))
            painter.drawText(self.viewport().rect().adjusted(10,0,-10,0),Qt.AlignCenter|Qt.TextWordWrap,self.hint)
            painter.end()
    def populate(self,rows):
        self.setSortingEnabled(False)
        self.setRowCount(0)
        self.setRowCount(len(rows))
        self.horizontalHeader().setSortIndicator(-1,Qt.DescendingOrder)
        for i,record in enumerate(rows):
            for j,(_,_,key,*style) in enumerate(self.columns):
                v=record.get(key)
                text=(style[0](v) if style else str(v)) if v is not None else '—'
                c=Cell(text)
                c.setData(Qt.UserRole,record)
                c.setData(Qt.UserRole+1,v)
                c.setToolTip(text)
                if key=='change' and v is not None:c.setForeground(QColor('#81dabe' if v>=0 else '#ff9577'))
                self.setItem(i,j,c)
        self.setSortingEnabled(True)
        if rows:self.setCurrentCell(0,0)
    def selected(self):
        item=self.currentItem()
        return item.data(Qt.UserRole) if item else None

class Daily(QWidget):
    def __init__(self):
        super().__init__();self.setMinimumHeight(92);self.setMaximumHeight(156)
        self.data=[]
        self.setMouseTracking(True)
    def load(self,data):
        self.data=data;self.update()
    def mouseMoveEvent(self,e):
        if self.data:
            index=max(0,min(len(self.data)-1,round((e.position().x()-10)*(len(self.data)-1)/(self.width()-20))))
            obj=self.data[index]
            self.setToolTip(f"{obj['date']}   ·   {fmt(obj['views'])} views   ·   {fmt(obj['minutes']/60)} hours watched")
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        w,h=self.width(),self.height()
        p.setPen(QColor('#98a0b0'))
        if not self.data:
            p.drawText(self.rect(),Qt.AlignCenter,'Daily channel views appear here after refresh.');p.end();return
        top=max([1]+[r['views'] for r in self.data])
        for i in range(3):
            y=19+i*(h-43)//2
            p.setPen(QColor('#393a40'));p.drawLine(10,y,w-10,y)
        p.setPen(QColor('#9ea6b6'))
        p.drawText(10,14,fmt(top)+' views')
        p.drawText(10,h-4,self.data[0]['date'])
        p.drawText(w-92,h-4,self.data[-1]['date'])
        path=QPainterPath()
        for i,k in enumerate(self.data):
            pt=QPointF(10+i*(w-20)/max(len(self.data)-1,1),h-24-(h-43)*k['views']/top)
            if i==0:path.moveTo(pt)
            else:path.lineTo(pt)
        if len(self.data)==1:path.lineTo(w-10,pt.y())
        p.setPen(QPen(QColor(ACCENT),2));p.drawPath(path)
        path.lineTo(w-10,h-24);path.lineTo(10,h-24);path.closeSubpath()
        fill=QLinearGradient(0,19,0,h-22);fill.setColorAt(0,QColor('#77e8c495'));fill.setColorAt(1,QColor('#08e8c495'))
        p.fillPath(path,fill);p.end()

class Insights(QDialog):
    launch=Signal(str)
    def __init__(self,parent):
        super().__init__(parent)
        self.host=parent
        self.setWindowTitle('Embercut   /   YouTube insights')
        self.resize(1120,749)
        self.setMinimumSize(905,630)
        self.job=None;self.stop=threading.Event();self.idea=None
        self.launch.connect(self.open_signin,Qt.QueuedConnection)
        self.research={}
        self.report={}
        l=QVBoxLayout(self);l.setContentsMargins(19,17,19,15);l.setSpacing(11)
        head,b=box(True,gap=9)
        b.addWidget(label('YouTube insights','head'))
        b.addStretch()
        self.identity=label('','muted')
        self.identity.setTextFormat(Qt.PlainText)
        b.addWidget(self.identity)
        self.help_btn=button('Setup',self.guide,'flat')
        b.addWidget(self.help_btn)
        self.link=button('Connect channel',self.change,'','publish')
        b.addWidget(self.link)
        l.addWidget(head)
        tabs,b=box(True,gap=4)
        group=QButtonGroup(self)
        self.pages=QStackedWidget()
        self.pages.addWidget(self.finder())
        self.pages.addWidget(self.analytics())
        for i,title in enumerate(['Topic finder','My channel']):
            btn=button(title,lambda i=i:self.pages.setCurrentIndex(i),'tab','search' if not i else 'chart')
            group.addButton(btn);btn.setCheckable(True);btn.setChecked(i==0)
            if not i:self.topic_tab=btn
            b.addWidget(btn)
        b.addStretch()
        b.addWidget(button('YouTube Studio ↗',lambda:QDesktopServices.openUrl(QUrl('https://studio.youtube.com/')),'flat'))
        l.addWidget(tabs)
        l.addWidget(self.pages,1)
        foot,b=box(True)
        self.status=note_label('')
        b.addWidget(self.status,1)
        self.progress=QProgressBar();self.progress.setTextVisible(False)
        self.progress.setFixedSize(97,7);self.progress.hide()
        b.addWidget(self.progress)
        self.close_btn=button('Close',self.reject)
        b.addWidget(self.close_btn)
        l.addWidget(foot)
        self.connected()
        cache=getattr(parent,'youtube_cache',{}) if parent.channel else {}
        if cache.get('previous'):
            self.research=cache['previous']
            self.topics.setText(cache['query'])
            self.period.setCurrentText(cache['period'])
            self.region.setCurrentText(cache['region'])
            self.length.setCurrentText(cache['length'])
            self.stats.populate(self.research['topics'])
            self.videos()
            self.status.setText('Showing session results from '+self.research.get('checked_at','')+'. Compare again to refresh.')
        if cache.get('report'):
            self.report=cache['report']
            self.interval.setCurrentText(cache['interval'])
            self.show_report()
    def finder(self):
        w,v=box(False,13,9,'panel')
        title,b=box(True)
        b.addWidget(label('Compare new 12-hour uploads','title'))
        b.addStretch()
        self.period=combo(['14 days','28 days','56 days','90 days'],'28 days')
        self.region=combo(list(REGIONS))
        self.length=combo(list(RANGES))
        for ctrl,width in [(self.period,112),(self.region,161),(self.length,171)]:ctrl.setFixedWidth(width);b.addWidget(ctrl)
        self.length.setToolTip('Near 12 hours includes 11h 30m to 12h 03m to allow for rounded metadata.')
        v.addWidget(title)
        v.addWidget(note_label('Enter up to five topics, separated by commas. Compare uploads from two equal periods using public YouTube results. Region controls availability. View counts are worldwide.'))
        search,b=box(True)
        self.topics=QLineEdit(STARTERS)
        self.topics.setPlaceholderText('fireplace ambience, rain sounds, sleep music')
        self.topics.setMaxLength(380)
        self.topics.setClearButtonEnabled(True)
        self.topics.addAction(icon('search'),QLineEdit.LeadingPosition)
        b.addWidget(self.topics,1)
        b.addWidget(button('Suggest topics',self.suggest,''))
        b.addWidget(button('Compare',self.scan,'accent','chart'))
        v.addWidget(search)
        self.stats=Table([('Topic',0,'topic'),('Recent',89,'recent',fmt),('Prior',76,'previous',fmt),
            ('Views / day',136,'average',fmt),('Prior / day',122,'prior_average',fmt),
            ('Change',110,'change',difference),('Last upload',130,'latest')])
        self.stats.hint='Choose topics above and use Compare to load public uploads.'
        self.stats.currentCellChanged.connect(self.videos)
        v.addWidget(self.stats,5)
        mid,b=box(True)
        self.samples=label('Matching videos','title')
        self.samples.setTextFormat(Qt.PlainText)
        b.addWidget(self.samples,1)
        self.showall=QCheckBox('All topics')
        self.showall.toggled.connect(self.videos);b.addWidget(self.showall)
        b.addWidget(button('Open on YouTube ↗',lambda:watch_url(self.matches.selected()),'flat'))
        b.addWidget(button('Create from topic',self.create,'ai','spark'))
        v.addWidget(mid)
        self.matches=Table([('Video',0,'title'),('Channel',166,'channel'),('Published',119,'date'),
            ('Length',104,'duration',stamp),('Views',104,'views',fmt),('Views / day',126,'per_day',fmt)])
        self.matches.hint='Select a topic to inspect the videos behind its numbers.'
        self.matches.itemDoubleClicked.connect(lambda *_:watch_url(self.matches.selected()))
        v.addWidget(self.matches,6)
        self.caveat=note_label('Views per day uses lifetime views divided by age, with a one-day minimum. Change compares sample averages when each half has at least three matches. These results do not measure search volume or predict earnings.')
        self.caveat.setToolTip(trends.METHODOLOGY)
        v.addWidget(self.caveat)
        return w
    def analytics(self):
        w,l=box(False,12,8,'panel')
        hdr,b=box(True)
        b.addWidget(label('Channel performance','title'))
        b.addStretch()
        self.interval=combo(['7 days','28 days','90 days','365 days'],'28 days')
        self.interval.setFixedWidth(125)
        b.addWidget(self.interval)
        b.addWidget(button('Refresh',self.fetch,'accent','chart'))
        l.addWidget(hdr)
        metrics,b=box(True,gap=9)
        self.metrics=[]
        for title in ['Views','Watch hours','Average view','Subscribers gained']:
            card,v=box(False,10,4,'card')
            val=label('—','head')
            v.addWidget(label(title,'muted'));v.addWidget(val)
            self.metrics.append(val);b.addWidget(card,1)
        l.addWidget(metrics)
        self.graph=Daily()
        l.addWidget(self.graph,3)
        row,b=box(True)
        self.performance_label=label('Top videos','title')
        b.addWidget(self.performance_label)
        b.addStretch()
        self.long_only=QCheckBox('Only videos near 12 hours')
        self.long_only.toggled.connect(self.show_report)
        b.addWidget(self.long_only)
        b.addWidget(button('Open video ↗',lambda:watch_url(self.top.selected()),'flat'))
        l.addWidget(row)
        self.top=Table([('Title',0,'title'),('Duration',110,'duration',stamp),('Views',120,'views',fmt),
            ('Hours',114,'minutes',lambda x:fmt(x/60)),('Avg. view',119,'average',stamp),('Subs gained',130,'subscribers',fmt)])
        self.top.itemDoubleClicked.connect(lambda *_:watch_url(self.top.selected()))
        l.addWidget(self.top,4)
        row,b=box(True)
        b.addWidget(label('YouTube searches that brought viewers to your channel','title'))
        b.addStretch()
        b.addWidget(button('Compare query',self.use_query,'flat','search'))
        l.addWidget(row)
        self.terms=Table([('Search query',0,'term'),('Views',125,'views',fmt),('Hours',118,'minutes',lambda x:fmt(x/60))])
        self.terms.itemDoubleClicked.connect(lambda *_:self.use_query())
        l.addWidget(self.terms,3)
        l.addWidget(note_label('The duration filter applies to the returned top videos. Totals, daily views and search terms cover the whole channel. YouTube may withhold recent days or low-volume results.'))
        return w
    def connected(self):
        ch=self.host.channel
        self.link.setText('Disconnect' if ch else 'Connect channel')
        name=ch.info['title'] if ch else 'No channel connected'
        self.identity.setText(self.identity.fontMetrics().elidedText(name,Qt.ElideRight,275))
        self.status.setText('Connected for this session. Choose Compare or Refresh to request data.' if ch else
            'Connect a YouTube channel to load data. Suggestions come from a local list.')
    def guide(self):
        msg=QMessageBox(self)
        msg.setWindowTitle('Connect a channel')
        msg.setTextFormat(Qt.RichText)
        msg.setText('Enable <a href="https://console.cloud.google.com/apis/library/youtube.googleapis.com">YouTube Data API v3</a> and <a href="https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com">YouTube Analytics API</a> in your Google Cloud project. Configure the consent screen, add your Google account as a test user if needed, and create a <a href="https://console.cloud.google.com/auth/clients">Desktop app OAuth client</a>.<br><br>Download the client JSON and select it with <b>Connect channel</b>. Sign in through your browser. Access covers channel data, analytics and uploads. Uploads require a separate review. Disconnect clears this session. <a href="https://myaccount.google.com/connections">Manage Google access</a>.<br><br><a href="https://www.youtube.com/t/terms">YouTube terms</a> &nbsp; <a href="https://policies.google.com/privacy">Google privacy</a>')
        msg.setTextInteractionFlags(Qt.TextBrowserInteraction)
        msg.exec()
    def change(self,after=None):
        if self.host.channel:
            self.host.channel.disconnect()
            self.host.channel=None
            self.host.youtube_cache={}
            self.report={};self.research={}
            self.stats.populate([]);self.videos();self.show_report()
            self.connected();return
        name,_=QFileDialog.getOpenFileName(self,'Choose your Google Desktop OAuth client JSON',str(Path.home()),'OAuth client (*.json)')
        if not name:return
        answer=QMessageBox.question(self,'Connect YouTube',
            'Sign in through Google to read your channel and analytics, search public videos, and enable uploads? '
            'Uploads require a separate review. Your connection lasts until you disconnect or quit Embercut.',
            QMessageBox.Yes|QMessageBox.Cancel,QMessageBox.Cancel)
        if answer!=QMessageBox.Yes:return
        def run():
            ch=Channel(name)
            ch.connect(self.launch.emit,self.stop)
            return ch
        def done(ch):
            self.host.channel=ch
            self.host.youtube_cache={}
            self.connected()
            if after:after()
        self.start('Finish sign-in in your browser…',run,done)
    def open_signin(self,url):
        if not self.stop.is_set() and not QDesktopServices.openUrl(QUrl(url)):
            self.stop.set()
            self.status.setText('The browser could not open. Check your default browser.')
    def start(self,title,fn,done):
        self.stop=threading.Event()
        self.status.setText(title);self.pages.setEnabled(False)
        self.link.setEnabled(False);self.close_btn.setText('Cancel')
        self.progress.setRange(0,0);self.progress.show()
        def reset():
            self.job=None;self.pages.setEnabled(True);self.link.setEnabled(True)
            self.progress.hide();self.close_btn.setText('Close')
        def ok(result):
            reset()
            if self.stop.is_set():self.status.setText('Request cancelled.')
            else:done(result)
        def fail(reason):
            reset()
            self.status.setText('Request cancelled.' if self.stop.is_set() else reason[:350])
        self.job=Job(lambda _:fn())
        self.job.start(ok,fail,self.show_progress)
    def show_progress(self,x):
        self.progress.setRange(0,1000);self.progress.setValue(round(x*1000))
    def suggest(self):
        self.topics.setText(', '.join(random.sample(list(trends.TOPICS),min(len(trends.TOPICS),4))))
    def scan(self):
        topics=parsed_topics(self.topics.text())
        if not 1<=len(topics)<=5:
            self.status.setText('Enter one to five distinct topics.');return
        if not self.host.channel:return self.change(self.scan)
        days=int(self.period.currentText().split()[0]);region=REGIONS[self.region.currentText()]
        lo,hi=RANGES[self.length.currentText()]
        def run():
            return trends.discover(self.host.channel,topics,days,region,self.stop,self.job.events.progress.emit,min_hours=lo,max_hours=hi)
        def done(result):
            self.host.youtube_cache={**getattr(self.host,'youtube_cache',{}),
                'previous':result,'query':self.topics.text(),'period':self.period.currentText(),
                'region':self.region.currentText(),'length':self.length.currentText()}
            self.research=result
            self.stats.populate(result['topics']);self.videos()
            self.status.setText(f"{region}   ·   {days//2} days per period   ·   {len(result['videos'])} matching videos   ·   {result.get('checked_at','')}   ·   Select a topic to see the sample.")
        self.start(f'Comparing recent and earlier uploads across {len(topics)} topics…',run,done)
    def videos(self,*_):
        row=self.stats.selected()
        topic=row['topic'] if row and not self.showall.isChecked() else ''
        items=[r for r in self.research.get('videos',[]) if not topic or topic in r.get('topics',[r['topic']])]
        self.matches.hint='No qualifying videos for this selection. Try a longer date range or broader duration.' if self.research else 'Select a topic to inspect the videos behind its numbers.'
        self.matches.populate(items)
        title=topic or 'Matching videos'
        if topic and row.get('low_sample'):title+='   ·   Small sample'
        self.samples.setText(self.samples.fontMetrics().elidedText(title,Qt.ElideRight,330))
    def fetch(self):
        if not self.host.channel:return self.change(self.fetch)
        days=int(self.interval.currentText().split()[0])
        def done(data):
            self.host.youtube_cache={**getattr(self.host,'youtube_cache',{}),
                'report':data,'interval':self.interval.currentText()}
            self.report=data;self.show_report()
            self.status.setText('  '.join(data.get('warnings',[])) or f'Channel analytics loaded for {days} days.')
        self.start('Reading YouTube Analytics…',lambda:self.host.channel.report(days,self.stop),done)
    def show_report(self):
        r=self.report
        totals=r.get('totals',{})
        for i,k in enumerate(['views','minutes','average','subscribers']):
            value=totals.get(k)
            self.metrics[i].setText('—' if value is None else stamp(value) if k=='average' else fmt(value/60 if k=='minutes' else value))
        dates='  ·  '+r['startDate']+' to '+r['endDate'] if 'startDate' in r else ''
        self.performance_label.setText('Top videos'+dates)
        self.graph.load(r.get('daily',[]))
        self.top.populate([v for v in r.get('videos',[]) if not self.long_only.isChecked() or 41400<=(v.get('duration') or 0)<=43380])
        self.terms.populate(r.get('terms',[]))
    def use_query(self):
        row=self.terms.selected()
        if row:
            self.topics.setText(row['term']);self.topic_tab.click()
        else:self.status.setText('Choose a channel search query first.')
    def create(self):
        row=self.stats.selected()
        topic=row['topic'] if row else (parsed_topics(self.topics.text()) or [''])[0]
        if not topic:return
        self.idea=topic
        self.accept()
    def reject(self):
        if self.job:
            self.stop.set();self.status.setText('Cancelling request…');return
        super().reject()
    def closeEvent(self,event):
        if self.job:self.reject();event.ignore()
        else:super().closeEvent(event)
