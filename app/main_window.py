import sys
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,
    QPushButton,QLabel,QLineEdit,QListWidget,QTextEdit,QTabWidget,QFileDialog,QMessageBox,
    QComboBox,QFormLayout,QDialog,QDialogButtonBox,QSplitter)
from PySide6.QtCore import Qt
from .db import initialize, list_papers, get_paper, get_pages, get_references, get_citation_contexts
from .pdf_import import import_pdf
from .citation_analysis import analyze_paper_citations
from .metadata_lookup import verify_doi
import json
from .ai_provider import load_config, save_config, ask

STYLE = '''QMainWindow{background:#f4f6fa} QWidget{font-size:13px} QPushButton{background:#2457a7;color:white;border:0;padding:8px 14px;border-radius:5px} QPushButton:hover{background:#174487} QLineEdit,QTextEdit,QListWidget,QComboBox{background:white;border:1px solid #d7dce5;border-radius:5px;padding:7px} QTabWidget::pane{border:1px solid #dce1e9;background:#fff} QTabBar::tab{padding:10px 18px;background:#e9edf4} QTabBar::tab:selected{background:white;color:#2457a7}'''

class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle('AI 模型设置'); self.resize(520,360)
        self.cfg=load_config(); layout=QVBoxLayout(self); form=QFormLayout()
        self.provider=QComboBox(); self.provider.addItems(['ollama','deepseek','openai']); self.provider.setCurrentText(self.cfg['provider'])
        self.ds=QLineEdit(self.cfg['deepseek_key']); self.ds.setEchoMode(QLineEdit.Password)
        self.oa=QLineEdit(self.cfg['openai_key']); self.oa.setEchoMode(QLineEdit.Password)
        self.dsm=QLineEdit(self.cfg['deepseek_model']); self.oam=QLineEdit(self.cfg['openai_model'])
        self.om=QLineEdit(self.cfg['ollama_model']); self.ou=QLineEdit(self.cfg['ollama_url'])
        form.addRow('当前模型',self.provider); form.addRow('DeepSeek API Key',self.ds); form.addRow('DeepSeek 模型',self.dsm)
        form.addRow('OpenAI API Key',self.oa); form.addRow('OpenAI 模型',self.oam); form.addRow('Ollama 模型',self.om); form.addRow('Ollama 地址',self.ou)
        layout.addLayout(form); layout.addWidget(QLabel('说明：ChatGPT Plus 订阅额度不能作为第三方 API 额度使用。API Key 将保存在 Windows 凭据管理器中。'))
        buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel); buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); layout.addWidget(buttons)
    def accept(self):
        self.cfg.update(provider=self.provider.currentText(),deepseek_key=self.ds.text().strip(),openai_key=self.oa.text().strip(),deepseek_model=self.dsm.text().strip(),openai_model=self.oam.text().strip(),ollama_model=self.om.text().strip(),ollama_url=self.ou.text().strip())
        try:
            save_config(self.cfg)
        except Exception as exc:
            QMessageBox.warning(self, '设置保存失败', str(exc))
            return
        super().accept()

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle('OpenSci Research | 智能文献研究平台'); self.resize(1180,760)
        tabs=QTabWidget(); self.setCentralWidget(tabs)
        self.library=QWidget(); self.build_library(); tabs.addTab(self.library,'文献库')
        self.assistant=QWidget(); self.build_assistant(); tabs.addTab(self.assistant,'AI 科研助手')
        self.citation=QWidget(); self.build_citation(); tabs.addTab(self.citation,'引用分析')
        self.statusBar().showMessage('本地模式：文献数据保存在本机')
        self.refresh()
    def build_library(self):
        root=QVBoxLayout(self.library); top=QHBoxLayout(); self.search=QLineEdit(); self.search.setPlaceholderText('搜索标题、作者或 DOI'); self.search.textChanged.connect(self.refresh)
        imp=QPushButton('导入 PDF'); imp.clicked.connect(self.import_files); top.addWidget(self.search); top.addWidget(imp); root.addLayout(top)
        split=QSplitter(); self.paper_list=QListWidget(); self.paper_list.currentRowChanged.connect(self.show_paper); self.paper_detail=QTextEdit(); self.paper_detail.setReadOnly(True); split.addWidget(self.paper_list); split.addWidget(self.paper_detail); split.setSizes([360,780]); root.addWidget(split)
    def build_assistant(self):
        root=QVBoxLayout(self.assistant); bar=QHBoxLayout(); settings=QPushButton('AI 模型设置'); settings.clicked.connect(self.settings); bar.addWidget(QLabel('模型可选：本地 Ollama / DeepSeek / OpenAI')); bar.addStretch(); bar.addWidget(settings); root.addLayout(bar)
        self.prompt=QTextEdit(); self.prompt.setPlaceholderText('输入问题，例如：总结当前选中文献的研究方法、控制策略、创新点和局限性……'); self.prompt.setMaximumHeight(130); root.addWidget(self.prompt)
        row=QHBoxLayout(); send=QPushButton('发送给 AI'); send.clicked.connect(self.run_ai); row.addWidget(send); root.addLayout(row)
        self.answer=QTextEdit(); self.answer.setReadOnly(True); self.answer.setPlaceholderText('AI 分析结果将显示在这里。请核对原文，不要将模型推断视为已验证事实。'); root.addWidget(self.answer)
    def build_citation(self):
        root=QVBoxLayout(self.citation)
        root.addWidget(QLabel('对当前选中的 PDF 进行本地引文上下文提取。当前仅支持常见数字型引用，如 [1]、[2,3]、[4-6]。'))
        bar=QHBoxLayout(); run=QPushButton('分析当前选中文献'); run.clicked.connect(self.analyze_citations)
        reload_btn=QPushButton('查看已保存结果'); reload_btn.clicked.connect(self.show_citations)
        ai_review=QPushButton('使用当前 AI 模型复核'); ai_review.clicked.connect(self.ai_review_citations)
        doi_check=QPushButton('联网核验当前论文 DOI'); doi_check.clicked.connect(self.verify_current_doi)
        bar.addWidget(run); bar.addWidget(reload_btn); bar.addWidget(ai_review); bar.addWidget(doi_check); bar.addStretch(); root.addLayout(bar)
        self.citation_result=QTextEdit(); self.citation_result.setReadOnly(True)
        self.citation_result.setPlaceholderText('分析结果将在此显示。每条记录包含引用上下文、参考文献候选、页码及启发式标签。')
        root.addWidget(self.citation_result)
        root.addWidget(QLabel('重要：Supporting / Contrasting / Mentioning 是本地词汇规则产生的候选标签，不是 Scite 官方统计；请结合原文复核。'))
    def refresh(self):
        self.paper_list.clear()
        for p in list_papers(self.search.text() if hasattr(self,'search') else ''):
            self.paper_list.addItem(f"{p['title']}  [{p['year'] or '年份未知'}]")
    def import_files(self):
        files,_=QFileDialog.getOpenFileNames(self,'选择论文 PDF','','PDF 文件 (*.pdf)')
        for f in files:
            try:
                title, page_count, char_count, ref_count, doi, inserted = import_pdf(f)
                state = '已导入' if inserted else '已存在，已补充提取信息'
                doi_text = doi or '未识别'
                self.statusBar().showMessage(
                    f'{state}：{title}（{page_count} 页，识别 {ref_count} 条参考文献候选，DOI：{doi_text}）',
                    10000,
                )
            except Exception as e: QMessageBox.warning(self,'导入失败',f'{f}\n{e}')
        self.refresh()
    def show_paper(self,index):
        if index<0:return
        rows=list_papers(self.search.text())
        if index>=len(rows):return
        p=get_paper(rows[index]['id'])
        pages=get_pages(p['id']); refs=get_references(p['id'])
        page_preview='\n\n'.join(f"【第 {r['page_number']} 页】\n{(r['page_text'] or '')[:1800]}" for r in pages[:8])
        ref_preview='\n'.join(f"- {r['raw_text']}\n  DOI：{r['doi'] or '未识别'}" for r in refs[:40]) or '未识别到参考文献列表（可能是扫描件或版式不常见）。'
        self.paper_detail.setPlainText(f"标题：{p['title']}\n作者：{p['authors']}\nDOI：{p['doi'] or '未识别'}\n文件：{p['path']}\n页数：{len(pages)}\n参考文献候选：{len(refs)} 条（尚未联网核验）\n\n========== 分页正文预览（最多前 8 页）==========\n{page_preview}\n\n========== 参考文献候选（需人工核验）==========\n{ref_preview}")

    def _selected_paper(self):
        row=self.paper_list.currentRow()
        if row < 0:
            raise RuntimeError('请先在“文献库”中选中一篇论文。')
        items=list_papers(self.search.text())
        if row >= len(items):
            raise RuntimeError('当前文献选择已失效，请重新选择。')
        return get_paper(items[row]['id'])

    def analyze_citations(self):
        try:
            paper=self._selected_paper()
            results=[vars(item) for item in analyze_paper_citations(paper['id'])]
            self._render_citations(paper, results)
            self.statusBar().showMessage(f'引文分析完成：发现 {len(results)} 条引用上下文候选',8000)
        except Exception as e:
            QMessageBox.information(self,'暂时无法分析',str(e))

    def show_citations(self):
        try:
            paper=self._selected_paper()
            self._render_citations(paper, get_citation_contexts(paper['id']))
        except Exception as e:
            QMessageBox.information(self,'暂时无法显示',str(e))

    def verify_current_doi(self):
        try:
            paper=self._selected_paper()
            if not paper['doi']:
                raise RuntimeError('当前论文没有识别到 DOI。可以先检查 PDF 首页或元数据。')
            self.citation_result.setPlainText('正在通过 Crossref 查询 DOI 元数据……')
            QApplication.processEvents()
            result=verify_doi(paper['doi'])
            if result.get('status') == 'verified':
                self.citation_result.setPlainText('DOI 核验成功（Crossref 返回匹配记录）\n\n'+json.dumps(result,ensure_ascii=False,indent=2))
            else:
                self.citation_result.setPlainText('未找到匹配记录\n\n'+json.dumps(result,ensure_ascii=False,indent=2))
        except Exception as e:
            QMessageBox.warning(self,'DOI 核验失败',str(e))

    def ai_review_citations(self):
        try:
            paper=self._selected_paper()
            rows=get_citation_contexts(paper['id'])
            if not rows:
                raise RuntimeError('请先点击“分析当前选中文献”，生成引用上下文候选。')
            evidence='\n\n'.join(f'页码：{r["page_number"]}；标记：{r["marker"]}；参考文献：{r["reference_text"]}\n上下文：{r["context"]}' for r in rows[:80])
            prompt=('请逐条复核以下论文引用上下文。对每条给出 Supporting、Contrasting 或 Mentioning；'
                    '必须引用上下文中的具体措辞解释判断。若证据不足，标记为不确定。不要推断上下文之外的作者意图，'
                    '不要修改页码和参考文献对应关系。以表格输出编号、页码、分类、证据、置信度。\n\n'+evidence)
            self.citation_result.setPlainText('正在调用当前 AI 模型复核……')
            QApplication.processEvents()
            self.citation_result.setPlainText(ask(prompt, system='你是严格的学术引文分类审查员。只根据提供的引用上下文判断；不得将猜测写成事实。'))
        except Exception as e:
            QMessageBox.warning(self,'AI 复核失败',str(e))

    def _render_citations(self, paper, results):
        if not results:
            self.citation_result.setPlainText('没有提取到可匹配的数字型引文上下文。请检查 PDF 是否包含可复制文本，以及参考文献是否以 [1]、[2] 等编号排列。')
            return
        blocks=[]
        for i,r in enumerate(results,1):
            blocks.append(f'[{i}] {r["stance"]}  |  置信度：{r["confidence"]:.0%}  |  第 {r["page_number"]} 页\n'
                f'引用标记：{r["marker"]}\n判断依据：{r["reason"]}\n引用上下文：{r["context"]}\n'
                f'对应参考文献候选：{r["reference_text"]}\n'+'-'*72)
        self.citation_result.setPlainText(f'论文：{paper["title"]}\n共 {len(results)} 条上下文候选。标签仅为启发式初筛。\n\n'+'\n'.join(blocks))

    def settings(self):
        try: SettingsDialog(self).exec()
        except Exception as exc: QMessageBox.warning(self,'设置加载失败',str(exc))
    def run_ai(self):
        prompt=self.prompt.toPlainText().strip()
        if not prompt:return
        row=self.paper_list.currentRow(); context=''
        if row>=0:
            items=list_papers(self.search.text())
            if row<len(items):
                p=get_paper(items[row]['id']); context=f"\n\n以下是用户当前选中文献的提取文本（可能不完整）：\n标题：{p['title']}\n正文：{(p['full_text'] or '')[:24000]}"
        self.answer.setPlainText('正在请求模型，请稍候……'); QApplication.processEvents()
        try: self.answer.setPlainText(ask(prompt+context))
        except Exception as e: self.answer.setPlainText(str(e))

def main():
    initialize()
    app=QApplication(sys.argv)
    if hasattr(app.styleHints(), 'setColorScheme'):
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setStyleSheet(STYLE)
    w=MainWindow(); w.show(); sys.exit(app.exec())
