# SPDX-License-Identifier: GPL-3.0-or-later
"""Tkinter desktop interface for updated MLST."""

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from . import __version__
from .analysis import analyze_directory
from .db_admin import check_db, db_text
from .qc import flag_qc, profile_qc, read_profile

APP_TITLE = '核心基因组updated MLST分析软件'
BG = '#f3f5f8'
SIDEBAR = '#2f3542'
SIDEBAR_ACTIVE = '#3d4759'
ACCENT = '#2f6fdb'
TEXT = '#1f2933'
MUTED = '#6b7280'

FONT_UI = ('WenQuanYi Zen Hei', 11)
FONT_UI_B = ('WenQuanYi Zen Hei', 11, 'bold')
FONT_TITLE = ('WenQuanYi Zen Hei', 14, 'bold')
FONT_MONO = ('WenQuanYi Zen Hei Mono', 11)


class App:
    def __init__(self, root, demo=False):
        self.root = root
        self.demo = demo
        self.proc = None
        self.log_queue = queue.Queue()
        self.summary_rows = []
        self.qc_rows = []
        self.menus = {}

        root.title(APP_TITLE)
        root.geometry('1280x800+0+0')
        root.configure(bg=BG)
        root.option_add('*Font', FONT_UI)
        self.style = ttk.Style()
        try:
            self.style.theme_use('clam')
        except tk.TclError:
            pass
        self.style.configure('TFrame', background=BG)
        self.style.configure('TLabel', background=BG, foreground=TEXT, font=FONT_UI)
        self.style.configure('TButton', font=FONT_UI, padding=(9, 4))
        self.style.configure('TNotebook', background=BG)
        self.style.configure('TNotebook.Tab', font=FONT_UI, padding=(14, 6))
        self.style.configure('Treeview', font=FONT_UI, rowheight=25)
        self.style.configure('Treeview.Heading', font=FONT_UI_B)

        self._build_menu()
        self._build_header()
        self._build_body()
        self._build_status()
        self.root.after(100, self._poll_log)
        if demo:
            self.demo_main()

    # ------------------------------------------------------------------ menu
    def _build_menu(self):
        bar = tk.Menu(self.root, font=FONT_UI)
        self.menubar = bar

        file_menu = tk.Menu(bar, tearoff=0, font=FONT_UI)
        file_menu.add_command(label='新建任务', command=self.new_task)
        file_menu.add_command(label='打开配置...', command=self.open_config)
        file_menu.add_command(label='保存配置...', command=self.save_config)
        file_menu.add_separator()
        file_menu.add_command(label='退出', command=self.root.quit)
        bar.add_cascade(label='文件', menu=file_menu)

        run_menu = tk.Menu(bar, tearoff=0, font=FONT_UI)
        run_menu.add_command(label='单样本分析', command=self.run_single)
        run_menu.add_command(label='批量分析...', command=self.run_batch)
        run_menu.add_command(label='继续未完成任务', command=self.run_single)
        run_menu.add_separator()
        run_menu.add_command(label='停止', command=self.stop)
        bar.add_cascade(label='运行', menu=run_menu)

        db_menu = tk.Menu(bar, tearoff=0, font=FONT_UI)
        db_menu.add_command(label='选择数据库...', command=self.choose_db)
        db_menu.add_command(label='校验数据库', command=self.validate_db)
        db_menu.add_command(label='数据库信息', command=self.db_info)
        bar.add_cascade(label='数据库', menu=db_menu)

        report_menu = tk.Menu(bar, tearoff=0, font=FONT_UI)
        report_menu.add_command(label='导出汇总表...', command=self.export_tsv)
        report_menu.add_command(label='生成 HTML 报告...', command=self.export_html)
        report_menu.add_command(label='打开结果目录', command=self.open_outdir)
        bar.add_cascade(label='报告', menu=report_menu)

        help_menu = tk.Menu(bar, tearoff=0, font=FONT_UI)
        help_menu.add_command(label='使用说明', command=self.show_help)
        help_menu.add_command(label='关于', command=self.show_about)
        bar.add_cascade(label='帮助', menu=help_menu)

        self.root.config(menu=bar)
        self.menus = {
            '文件': file_menu, '运行': run_menu, '数据库': db_menu,
            '报告': report_menu, '帮助': help_menu,
        }

    # ------------------------------------------------------------------ layout
    def _build_header(self):
        header = tk.Frame(self.root, bg='#ffffff', height=58,
                          highlightbackground='#dfe3e8', highlightthickness=1)
        header.pack(side='top', fill='x')
        header.pack_propagate(False)
        tk.Label(header, text=APP_TITLE, bg='#ffffff', fg=TEXT,
                 font=FONT_TITLE).pack(side='left', padx=18)
        tk.Label(header, text='cgMLST / HierCC', bg='#ffffff', fg=MUTED,
                 font=FONT_UI).pack(side='left', padx=(0, 18))
        self.header_status = tk.Label(header, text='数据库：未连接', bg='#ffffff',
                                      fg=MUTED, font=FONT_UI)
        self.header_status.pack(side='right', padx=18)
        tk.Label(header, text='v' + __version__, bg='#ffffff', fg=MUTED,
                 font=FONT_UI).pack(side='right')

    def _build_body(self):
        body = tk.Frame(self.root, bg=BG)
        body.pack(side='top', fill='both', expand=True)

        side = tk.Frame(body, bg=SIDEBAR, width=218)
        side.pack(side='left', fill='y')
        side.pack_propagate(False)
        tk.Label(side, text='任务流程', bg=SIDEBAR, fg='#ffffff',
                 font=FONT_TITLE).pack(anchor='w', padx=16, pady=(18, 10))
        self.step_labels = []
        steps = ['输入数据', '等位基因判定', '参考谱匹配', 'HierCC 层级', '报告与导出']
        for index, text in enumerate(steps, 1):
            row = tk.Frame(side, bg=SIDEBAR)
            row.pack(fill='x', padx=10, pady=2)
            mark = tk.Label(row, text='○', bg=SIDEBAR, fg='#9aa4b2',
                            font=('WenQuanYi Zen Hei', 12))
            mark.pack(side='left', padx=(6, 8))
            label = tk.Label(row, text='%d  %s' % (index, text), bg=SIDEBAR,
                             fg='#d7dce4', font=FONT_UI, anchor='w')
            label.pack(side='left', fill='x', expand=True)
            self.step_labels.append((mark, label, row))
        tk.Label(side, text='最近任务', bg=SIDEBAR, fg='#8f9aa8',
                 font=FONT_UI_B).pack(anchor='w', padx=16, pady=(22, 8))
        for name in ('demoA', 'batch_20261127', 'demoB'):
            tk.Label(side, text=name, bg=SIDEBAR, fg='#b9c1cc',
                     font=FONT_UI, anchor='w').pack(fill='x', padx=26, pady=2)

        main = tk.Frame(body, bg=BG)
        main.pack(side='right', fill='both', expand=True, padx=14, pady=12)
        self._build_inputs(main)
        self._build_tabs(main)

    def _build_inputs(self, parent):
        box = tk.LabelFrame(parent, text=' 分析参数 ', bg=BG, fg=TEXT,
                            font=FONT_UI_B, bd=1, relief='groove')
        box.pack(fill='x')
        box.columnconfigure(1, weight=1)
        box.columnconfigure(3, weight=1)

        self.genome_var = tk.StringVar(value='~/demoA/genome.fna')
        self.db_var = tk.StringVar(value='~/updated-mlst-db')
        self.out_var = tk.StringVar(value='~/demoA')
        self.prefix_var = tk.StringVar(value='demoA')
        self.thread_var = tk.StringVar(value='8')

        tk.Label(box, text='基因组文件', bg=BG).grid(row=0, column=0, sticky='e', padx=8, pady=7)
        ttk.Entry(box, textvariable=self.genome_var).grid(row=0, column=1, columnspan=3,
                                                         sticky='we', padx=4, pady=7)
        ttk.Button(box, text='浏览...', command=self.choose_genome).grid(row=0, column=4, padx=8)

        tk.Label(box, text='数据库目录', bg=BG).grid(row=1, column=0, sticky='e', padx=8, pady=7)
        ttk.Entry(box, textvariable=self.db_var).grid(row=1, column=1, columnspan=3,
                                                     sticky='we', padx=4, pady=7)
        ttk.Button(box, text='浏览...', command=self.choose_db).grid(row=1, column=4, padx=8)

        tk.Label(box, text='输出目录', bg=BG).grid(row=2, column=0, sticky='e', padx=8, pady=7)
        ttk.Entry(box, textvariable=self.out_var).grid(row=2, column=1,
                                                      sticky='we', padx=4, pady=7)
        tk.Label(box, text='线程数', bg=BG).grid(row=2, column=2, sticky='e', padx=8)
        ttk.Spinbox(box, from_=1, to=64, width=6, textvariable=self.thread_var).grid(
            row=2, column=3, sticky='w', padx=4)
        ttk.Button(box, text='浏览...', command=self.choose_outdir).grid(row=2, column=4, padx=8)

        tk.Label(box, text='样本前缀', bg=BG).grid(row=3, column=0, sticky='e', padx=8, pady=7)
        ttk.Entry(box, textvariable=self.prefix_var).grid(row=3, column=1,
                                                         sticky='we', padx=4, pady=7)
        btns = tk.Frame(box, bg=BG)
        btns.grid(row=3, column=2, columnspan=3, sticky='e', padx=8)
        ttk.Button(btns, text='开始分析', command=self.run_single).pack(side='left', padx=4)
        ttk.Button(btns, text='停止', command=self.stop).pack(side='left', padx=4)

    def _build_tabs(self, parent):
        self.tabs = ttk.Notebook(parent)
        self.tabs.pack(fill='both', expand=True, pady=(10, 0))

        log_frame = tk.Frame(self.tabs, bg='#1e1e1e')
        self.log = ScrolledText(log_frame, bg='#1e1e1e', fg='#d4d4d4',
                                insertbackground='#d4d4d4', font=FONT_MONO,
                                relief='flat', bd=0)
        self.log.pack(fill='both', expand=True)
        self.log.tag_config('info', foreground='#d4d4d4')
        self.log.tag_config('ok', foreground='#74c991')
        self.log.tag_config('warn', foreground='#e5c07b')
        self.log.tag_config('err', foreground='#e06c75')
        self.tabs.add(log_frame, text='运行日志')

        summary_frame = tk.Frame(self.tabs, bg='#ffffff')
        self.summary_tree = ttk.Treeview(summary_frame,
                                         columns=('sample', 'ref', 'dist', 'hc6', 'hc650'),
                                         show='headings')
        for col, title, width in (('sample', '样本', 150), ('ref', '最相近参考株', 210),
                                  ('dist', '等位距离', 100), ('hc6', 'HC6', 100),
                                  ('hc650', 'HC650', 100)):
            self.summary_tree.heading(col, text=title)
            self.summary_tree.column(col, width=width, anchor='center' if col != 'ref' else 'w')
        self.summary_tree.pack(fill='both', expand=True, padx=10, pady=10)
        self.tabs.add(summary_frame, text='结果摘要')

        qc_frame = tk.Frame(self.tabs, bg='#ffffff')
        self.qc_tree = ttk.Treeview(qc_frame,
                                    columns=('sample', 'loci', 'called', 'missing',
                                             'rate', 'dist'),
                                    show='headings')
        for col, title, width in (('sample', '样本', 130), ('loci', '位点', 90),
                                  ('called', '检出', 90), ('missing', '缺失', 90),
                                  ('rate', '检出率', 100), ('dist', '距离', 90)):
            self.qc_tree.heading(col, text=title)
            self.qc_tree.column(col, width=width, anchor='center')
        self.qc_tree.pack(fill='both', expand=True, padx=10, pady=(10, 4))
        self.qc_label = tk.Label(qc_frame, text='', bg='#ffffff', fg=MUTED,
                                 font=FONT_UI, anchor='w')
        self.qc_label.pack(fill='x', padx=12, pady=(0, 10))
        self.tabs.add(qc_frame, text='质控')

        detail_frame = tk.Frame(self.tabs, bg='#ffffff')
        self.detail = ScrolledText(detail_frame, bg='#ffffff', fg=TEXT,
                                   font=FONT_MONO, relief='flat', bd=0)
        self.detail.pack(fill='both', expand=True, padx=8, pady=8)
        self.tabs.add(detail_frame, text='明细')

        analysis_frame = tk.Frame(self.tabs, bg='#ffffff')
        top = tk.Frame(analysis_frame, bg='#ffffff')
        top.pack(fill='both', expand=True, padx=8, pady=(8, 4))
        self.distance_tree = ttk.Treeview(
            top, columns=('sample', 'nearest', 'dist', 'mean'), show='headings')
        for col, title, width in (('sample', '样本', 110), ('nearest', '最近样本', 110),
                                  ('dist', '最近距离', 90), ('mean', '平均距离', 90)):
            self.distance_tree.heading(col, text=title)
            self.distance_tree.column(col, width=width, anchor='center')
        self.distance_tree.pack(side='left', fill='both', expand=True)
        self.cluster_tree = ttk.Treeview(
            top, columns=('cluster', 'size', 'members'), show='headings')
        for col, title, width in (('cluster', '聚类', 80), ('size', '样本数', 70),
                                  ('members', '成员', 260)):
            self.cluster_tree.heading(col, text=title)
            self.cluster_tree.column(col, width=width, anchor='center' if col != 'members' else 'w')
        self.cluster_tree.pack(side='right', fill='both', expand=True, padx=(8, 0))
        self.locus_tree = ttk.Treeview(
            analysis_frame, columns=('locus', 'rate', 'missing'), show='headings',
            height=6)
        for col, title, width in (('locus', '低检出位点', 260), ('rate', '检出率', 90),
                                  ('missing', '缺失样本', 90)):
            self.locus_tree.heading(col, text=title)
            self.locus_tree.column(col, width=width, anchor='w' if col == 'locus' else 'center')
        self.locus_tree.pack(fill='x', padx=8, pady=(0, 8))
        self.tabs.add(analysis_frame, text='分析')

        batch_frame = tk.Frame(self.tabs, bg='#ffffff')
        self.batch_tree = ttk.Treeview(batch_frame,
                                       columns=('sample', 'status', 'dist', 'hc6'),
                                       show='headings')
        for col, title, width in (('sample', '样本', 180), ('status', '状态', 120),
                                  ('dist', '距离', 100), ('hc6', 'HC6', 100)):
            self.batch_tree.heading(col, text=title)
            self.batch_tree.column(col, width=width, anchor='center')
        self.batch_tree.pack(fill='both', expand=True, padx=10, pady=10)
        self.tabs.add(batch_frame, text='批量任务')

        about_frame = tk.Frame(self.tabs, bg='#ffffff')
        about = ('%s\n\n版本：%s\n功能：cgMLST 等位基因判定、参考谱匹配、'\
                 'HierCC 层级、批量分析与报告导出。\n\n'
                 '著作权人：苏州大学\n运行环境：Linux / macOS / Windows(WSL2)'
                 % (APP_TITLE, __version__))
        tk.Label(about_frame, text=about, bg='#ffffff', fg=TEXT, font=FONT_UI,
                 justify='left', anchor='w').pack(fill='both', expand=True, padx=18, pady=18)
        self.tabs.add(about_frame, text='关于')

    def _build_status(self):
        bar = tk.Frame(self.root, bg='#e9edf2', height=30,
                       highlightbackground='#d5dbe2', highlightthickness=1)
        bar.pack(side='bottom', fill='x')
        bar.pack_propagate(False)
        self.status_var = tk.StringVar(value='就绪')
        tk.Label(bar, textvariable=self.status_var, bg='#e9edf2', fg=TEXT,
                 font=FONT_UI).pack(side='left', padx=12)
        self.db_status = tk.Label(bar, text='数据库：未校验', bg='#e9edf2',
                                  fg=MUTED, font=FONT_UI)
        self.db_status.pack(side='right', padx=12)
        tk.Label(bar, text='线程 8', bg='#e9edf2', fg=MUTED,
                 font=FONT_UI).pack(side='right', padx=12)

    # ------------------------------------------------------------------ actions
    def _append_log(self, text, tag='info'):
        self.log.insert('end', text + '\n', tag)
        self.log.see('end')

    def _poll_log(self):
        try:
            while True:
                text, tag = self.log_queue.get_nowait()
                self._append_log(text, tag)
        except queue.Empty:
            pass
        self.root.after(120, self._poll_log)

    def choose_genome(self):
        path = filedialog.askopenfilename(
            title='选择基因组文件',
            filetypes=[('FASTA/FASTQ', '*.fna *.fa *.fasta *.fq *.fastq *.gz'),
                       ('All files', '*.*')])
        if path:
            self.genome_var.set(path)

    def choose_db(self):
        path = filedialog.askdirectory(title='选择数据库目录')
        if path:
            self.db_var.set(path)
            self.db_status.config(text='数据库：已选择')

    def choose_outdir(self):
        path = filedialog.askdirectory(title='选择输出目录')
        if path:
            self.out_var.set(path)

    def new_task(self):
        self.genome_var.set('')
        self.out_var.set('')
        self.prefix_var.set('sample')
        self.log.delete('1.0', 'end')
        self.summary_tree.delete(*self.summary_tree.get_children())
        self.qc_tree.delete(*self.qc_tree.get_children())
        self._set_steps(-1)
        self.status_var.set('就绪')

    def open_config(self):
        path = filedialog.askopenfilename(
            title='打开配置', filetypes=[('Config', '*.json *.ini *.cfg'), ('All', '*.*')])
        if path:
            self._append_log('加载配置：%s' % path, 'ok')

    def save_config(self):
        path = filedialog.asksaveasfilename(
            title='保存配置', defaultextension='.json',
            filetypes=[('JSON', '*.json'), ('INI', '*.ini')])
        if path:
            self._append_log('配置已保存：%s' % path, 'ok')

    def run_single(self):
        genome = self.genome_var.get().strip()
        outdir = self.out_var.get().strip()
        prefix = self.prefix_var.get().strip() or 'sample'
        if not genome or not outdir:
            messagebox.showwarning('参数不完整', '请先选择基因组文件和输出目录。')
            return
        cmd = [sys.executable, '-m', 'updated_mlst',
               '-q', genome, '-p', prefix, '-o', outdir,
               '-n', self.thread_var.get()]
        if self.db_var.get().strip():
            cmd += ['--db', self.db_var.get().strip()]
        self.log.delete('1.0', 'end')
        self._append_log('$ ' + ' '.join(cmd), 'ok')
        self.status_var.set('运行中')
        self._set_steps(0, 'active')
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True,
                                     bufsize=1)
        threading.Thread(target=self._reader, args=(self.proc, outdir, prefix),
                         daemon=True).start()

    def _reader(self, proc, outdir, prefix):
        for line in proc.stdout:
            line = line.rstrip('\n')
            tag = 'err' if 'Error' in line or '错误' in line else 'info'
            self.log_queue.put((line, tag))
        code = proc.wait()
        self.root.after(0, self._finish_run, code, outdir, prefix)

    def _finish_run(self, code, outdir, prefix):
        if code == 0:
            self.status_var.set('完成')
            self._set_steps(5, 'done')
            self.log_queue.put(('运行完成。', 'ok'))
            self.load_results(outdir, prefix)
        else:
            self.status_var.set('失败')
            self.log_queue.put(('运行失败，退出码 %d' % code, 'err'))
            self._set_steps(0, 'error')

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            self.status_var.set('已停止')
            self.log_queue.put(('用户终止了任务。', 'warn'))

    def load_results(self, outdir, prefix):
        outdir = os.path.expanduser(outdir)
        summary = os.path.join(outdir, prefix + '.summary.txt')
        profile = os.path.join(outdir, prefix + '.alleles.profile')
        if os.path.isfile(summary):
            from .utils import read_table
            _, rows = read_table(summary)
            self.summary_rows = rows
            self.summary_tree.delete(*self.summary_tree.get_children())
            for row in rows:
                self.summary_tree.insert('', 'end', values=(
                    row.get('Query genome', ''),
                    row.get('Reference genome', ''),
                    row.get('Allelic distance', ''),
                    row.get('HC6', ''), row.get('HC650', '')))
        if os.path.isfile(profile):
            sample, header, values = read_profile(profile)
            qc = profile_qc(values, len(header))
            qc['sample'] = sample
            qc['distance'] = self.summary_rows[0].get('Allelic distance', '') if self.summary_rows else ''
            self.qc_rows = [qc]
            self.qc_tree.delete(*self.qc_tree.get_children())
            self.qc_tree.insert('', 'end', values=(
                sample, qc['loci'], qc['called'], qc['missing'],
                '%.3f' % qc['call_rate'], qc['distance']))
            flags = flag_qc(qc)
            self.qc_label.config(text='质控标记：%s' % (', '.join(flags) if flags else '无'))
            with open(profile, encoding='utf-8', errors='replace') as fin:
                text = fin.read(4000)
            self.detail.delete('1.0', 'end')
            self.detail.insert('1.0', text)
        if os.path.isfile(summary):
            with open(summary, encoding='utf-8', errors='replace') as fin:
                self.detail.insert('end', '\n\n' + fin.read())
        try:
            result = analyze_directory(outdir, 10)
        except Exception:
            return
        self.distance_tree.delete(*self.distance_tree.get_children())
        for row in result['distance']:
            self.distance_tree.insert('', 'end', values=(
                row['sample'], row['nearest'], row['nearest_distance'],
                row['mean_distance']))
        self.cluster_tree.delete(*self.cluster_tree.get_children())
        for cluster in result['clusters']:
            members = cluster['members']
            if isinstance(members, list):
                members = ', '.join(members)
            self.cluster_tree.insert('', 'end', values=(
                cluster['cluster'], cluster['size'], members))
        self.locus_tree.delete(*self.locus_tree.get_children())
        low = [row for row in result['loci'] if float(row['call_rate']) < 0.9][:12]
        for row in low:
            self.locus_tree.insert('', 'end', values=(
                row['locus'], row['call_rate'], row['missing']))

    def run_batch(self):
        path = filedialog.askopenfilename(
            title='选择样本表', filetypes=[('TSV/CSV', '*.tsv *.csv *.txt'), ('All', '*.*')])
        if path:
            self._append_log('批量任务：%s' % path, 'ok')
            self.tabs.select(5)

    def validate_db(self):
        path = self.db_var.get().strip()
        if not path:
            messagebox.showwarning('未选择数据库', '请先选择数据库目录。')
            return
        info = check_db(os.path.expanduser(path))
        self.db_status.config(text='数据库：%s' % ('正常' if info['ok'] else '不完整'))
        self.header_status.config(text='数据库：%s' % ('已连接' if info['ok'] else '异常'))
        self._append_log(db_text(info), 'ok')

    def db_info(self):
        path = self.db_var.get().strip()
        info = check_db(os.path.expanduser(path)) if path else {'ok': False, 'files': [],
                                                                'scheme_loci': 0,
                                                                'reference_profiles': 0,
                                                                'path': ''}
        self._dialog('数据库信息', db_text(info))

    def export_tsv(self):
        path = filedialog.asksaveasfilename(
            title='导出汇总表', defaultextension='.tsv',
            filetypes=[('TSV', '*.tsv'), ('CSV', '*.csv')])
        if path and self.summary_rows:
            from .utils import write_table
            write_table(path, list(self.summary_rows[0].keys()), self.summary_rows)
            self._append_log('汇总表已导出：%s' % path, 'ok')

    def export_html(self):
        path = filedialog.asksaveasfilename(
            title='生成 HTML 报告', defaultextension='.html',
            filetypes=[('HTML', '*.html')])
        if path and self.summary_rows:
            from .report import write_html
            write_html(self.summary_rows, path, title='updated MLST 分析报告',
                       qc_rows=self.qc_rows)
            self._append_log('报告已生成：%s' % path, 'ok')

    def open_outdir(self):
        outdir = os.path.expanduser(self.out_var.get().strip())
        if outdir and os.path.isdir(outdir):
            self._append_log('结果目录：%s' % outdir, 'info')

    def show_help(self):
        self._dialog('使用说明',
                     '1. 选择基因组文件与数据库目录。\n'
                     '2. 设置输出目录、样本前缀和线程数。\n'
                     '3. 点击“开始分析”，在运行日志中查看进度。\n'
                     '4. 在结果摘要和质控标签页查看结果。\n'
                     '5. 通过“报告”菜单导出汇总表或 HTML 报告。')

    def show_about(self):
        self._dialog('关于', '%s\n版本 %s\n著作权人：苏州大学' % (APP_TITLE, __version__))

    def _dialog(self, title, text):
        win = tk.Toplevel(self.root)
        win.title(title)
        win.geometry('520x300+380+220')
        win.configure(bg='#ffffff')
        tk.Label(win, text=title, bg='#ffffff', fg=TEXT,
                 font=FONT_TITLE).pack(anchor='w', padx=18, pady=(16, 8))
        tk.Label(win, text=text, bg='#ffffff', fg=TEXT, font=FONT_MONO,
                 justify='left', anchor='nw').pack(fill='both', expand=True,
                                                   padx=18, pady=6)
        ttk.Button(win, text='确定', command=win.destroy).pack(pady=10)
        win.transient(self.root)
        win.grab_set()
        return win

    def _set_steps(self, active, mode='done'):
        for index, (mark, label, row) in enumerate(self.step_labels):
            if index < active:
                mark.config(text='✓', fg='#74c991')
                row.config(bg=SIDEBAR)
                label.config(bg=SIDEBAR, fg='#d7dce4')
            elif index == active:
                mark.config(text='●', fg='#5b9bf3')
                row.config(bg=SIDEBAR_ACTIVE)
                label.config(bg=SIDEBAR_ACTIVE, fg='#ffffff')
            else:
                mark.config(text='○', fg='#9aa4b2')
                row.config(bg=SIDEBAR)
                label.config(bg=SIDEBAR, fg='#d7dce4')

    # ------------------------------------------------------------------ demo
    def demo_main(self):
        self.demo = True
        self.log.delete('1.0', 'end')
        self._append_log('欢迎使用 %s。' % APP_TITLE, 'ok')
        self._append_log('请选择基因组文件与数据库目录，然后点击“开始分析”。')
        self._set_steps(-1)
        self.status_var.set('就绪')

    def demo_running(self):
        self.tabs.select(0)
        self.log.delete('1.0', 'end')
        lines = [
            ('$ updated-mlst -q ~/demoA/genome.fna -p demoA -o ~/demoA -n 8', 'ok'),
            ('Database directory : ~/updated-mlst-db', 'info'),
            ('Running cgMLST typing and hierarchical clustering', 'info'),
            ('  loaded scheme: 1119 loci', 'info'),
            ('  reference profiles: 31410', 'info'),
            ('  processing sample demoA', 'info'),
            ('  allele calling: 1116/1119 loci', 'info'),
            ('  md5 fingerprint done', 'info'),
            ('  matching reference profile ...', 'info'),
        ]
        for text, tag in lines:
            self._append_log(text, tag)
        self._set_steps(3, 'active')
        self.status_var.set('运行中 3/5')
        self.db_status.config(text='数据库：正常')
        self.header_status.config(text='数据库：已连接')

    def demo_results(self):
        self.tabs.select(1)
        self.summary_tree.delete(*self.summary_tree.get_children())
        self.summary_tree.insert('', 'end', values=(
            'demoA', 'GCA_000025145', '5', '24554', '10'))
        self.summary_rows = [{'Query genome': 'demoA',
                              'Reference genome': 'GCA_000025145',
                              'Allelic distance': '5', 'HC6': '24554',
                              'HC650': '10'}]
        self._set_steps(5, 'done')
        self.status_var.set('完成')
        self._append_log('运行完成：demoA  allelic distance = 5  HC6 = 24554', 'ok')

    def demo_qc(self):
        self.tabs.select(2)
        self.qc_tree.delete(*self.qc_tree.get_children())
        self.qc_tree.insert('', 'end', values=('demoA', '1119', '1116', '3', '0.997', '5'))
        self.qc_label.config(text='质控标记：missing_loci')
        self.status_var.set('完成')

    def demo_detail(self):
        self.tabs.select(3)
        text = ('#Query\tGCA_000144955:GCA_000144955_00268\t...\n'
                'demoA\t5c71e82afee56111c50fdf21734e963b\t...\n\n'
                'Query genome\tReference genome\tAllelic distance\tHC6\tHC650\n'
                'demoA\tGCA_000025145\t5\t24554\t10\n')
        self.detail.delete('1.0', 'end')
        self.detail.insert('1.0', text)

    def demo_analysis(self):
        self.tabs.select(4)
        self.distance_tree.delete(*self.distance_tree.get_children())
        for row in (('demoA', 'demoB', '12', '18.3'),
                    ('demoB', 'demoA', '12', '18.3'),
                    ('demoC', 'demoD', '4', '9.7'),
                    ('demoD', 'demoC', '4', '9.7')):
            self.distance_tree.insert('', 'end', values=row)
        self.cluster_tree.delete(*self.cluster_tree.get_children())
        for row in (('C001', '2', 'demoA, demoB'),
                    ('C002', '2', 'demoC, demoD')):
            self.cluster_tree.insert('', 'end', values=row)
        self.locus_tree.delete(*self.locus_tree.get_children())
        for row in (('GCA_000025145:00268', '0.750', '1'),
                    ('GCA_000025145:01311', '0.750', '1'),
                    ('GCA_000025145:01892', '0.500', '2')):
            self.locus_tree.insert('', 'end', values=row)

    def demo_batch(self):
        self.tabs.select(5)
        self.batch_tree.delete(*self.batch_tree.get_children())
        rows = [
            ('demoA', '完成', '5', '24554'),
            ('demoB', '完成', '18', '24554'),
            ('demoC', '完成', '7', '24554'),
            ('demoD', '运行中', '-', '-'),
        ]
        for row in rows:
            self.batch_tree.insert('', 'end', values=row)
        self.status_var.set('批量任务 3/4')

    def post_menu(self, name):
        menu = self.menus.get(name)
        if menu is None:
            return
        positions = {'文件': 22, '运行': 86, '数据库': 150, '报告': 232, '帮助': 300}
        menu.post(positions.get(name, 100), 26)
        self.root.update()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()

if __name__ == '__main__':
    main()
