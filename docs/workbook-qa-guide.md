# 习题册做题本独立 QA

本目录只验收普通书 TeX → 无答案做题本的语义提取与排版输出，不修改普通书、不生成任何已省略的内容，也不表示公开分发授权。原扫描 PDF 不作为输入；只在显式指定已编译的做题本 PDF 时验证其题锚、书签、链接和可见文字。不使用 OCR。

## 运行

Python 3.10+，源代码检查依赖标准库，PDF 检查另需 PyMuPDF (fitz)。路径按本地项目位置替换。JSON 只含题键、印页范围、计数和哈希，不包含题干或答案正文。

    python -B audit_workbook.py --latex <普通书项目/latex> --bank os
    python -B audit_workbook.py --latex <普通书项目/latex> --bank ds
    python -B -m unittest test_audit_workbook

审稿人独立指定样张真实键，按源题顺序排列；不能直接照生成器清单作为预期集合，否则可能掩盖漏题。全书使用 --all，而非按原印页一页一题。

    python -B audit_workbook.py --latex <project/latex> --bank os --generated <project/latex/workbook/sample.tex> --keys ose.p2.c01.choice.001 ose.p2.c01.choice.002 ose.p2.c01.fill.028 ose.p2.c02.short.034 ose.p2.c02.short.035 ose.p2.c02.short.036 ose.p2.c02.application.040 ose.p2.c07.choice.009 --sidecar <project/latex/workbook/sample-index.json> --pdf <compiled-workbook.pdf> --log <final-xelatex.log> --json os-sample-qa.json

    python -B audit_workbook.py --latex <project/latex> --bank ds --generated <project/latex/workbook-sample.tex> --keys c1.single.6 c1.single.7 c1.single.8 c6.short.1 c6.short.2 c6.short.3 c6.short.4 lab.1.1 course.1 course.2 --sidecar <project/latex/workbook-snippets/manifest.json> --pdf <compiled-workbook.pdf> --log <final-xelatex.log> --json ds-sample-qa.json

    python -B audit_workbook.py --latex <project/latex> --bank ds --generated <workbook.tex> --all --sidecar <manifest.json> --pdf <compiled-workbook.pdf> --log <final-xelatex.log> --json final-qa.json

返回码：0=机器检查通过；1=失败，必须处理；2=自动识别需人工复查事项，不能宣称无问题。默认 --style wbproblem，参数为 {题键}{题型}{显示题号}，兼容旧 --style WBitem 五参数宏。--prefix wb. 是 PDF 的真实题锚前缀（目录分组锚不计题）。若生成工程不在源 latex/ 下，指定 --compiled-root <生成工程根> 以核对资源字节及生成片段。

## 独立核验策略

- **角色与全集**：顺序扫描 pNNN.tex，区分 question、answer、answerkey、questionfigure 的真实边界，验证跨页成对、唯一键、题型一致和答格/外置图所有者。不同章或类型的原题编号允许重复，稳定键不允许重复。OS 每题要么有独答，要么有集中答案格，不可两者重叠；DS 实验1的20项任务只拥有原书共有提示，不虚造独立答案。每道题记录原印页跨度，禁止续页、子问、题图或表格行另开题号。
- **内容白名单**：每个 wbproblem 仅由该键的原始 question 和明确拥有的题图组成。消去明确的印页控制、展示包装、链接目标差异；保留原题号、给定条件、选项、子问、公式、文字和代码。代码环境保留 %、括号、换行等字面内容，代码内伪标签不当成角色。逐题比对标准化 TeX 及 SHA-256；漏选项、改数据、加答案均不能用于通过。只展开生成目录 workbook-snippets/<题键>.tex，禁止注入普通书 pNNN.tex；原图资源只允许白名单下依赖，并核字节哈希。新题库特殊宏或额外卷前布局需具体适配、人工审批，不放宽成“相似度足够”。
- **图与表**：OS 印99旁排进程图只属于35题，不能复制给相邻34/36；印100题40应保留空表。DS 印150–151四幅原版合排图遵循 latex/assets/cn3-figure-map.json：fig.6.17/18/19/20 分别附于 c6.short.1/2/3/4，仅对应单图、原图注、同矢量资产，题4附表6.1。原页双题合排图不复制入单题。
- **实验共用题干与提示**：实验1在首个且相关任务之前只出现一次印246【实验内容】后的共同给定条件；印261共有提示属于 answerkey{lab.1}，不能导出。题目给定输入/输出样例属于测试合同，应保留。课程设计各仍一整道题，course.2 给定表课2.1、图课2.1–2.4必须随题，之后运行参考图、答题算法、调试提示及解答代码必须剔除。存在 docs/workbook-special-contexts.json 时核全部29任务实际键、跨度、型和必要题图表。
- **答案泄漏**：禁止答案角色、答案格、答案专用锚与宏，以及无法归属的游离内容。长中文答案指纹在生成源码正文外和编译后的 PDF 再筛一遍；只报告涉及的题键和命中数量，不回显文字。该算法是补充检测，不是任意改写、短符号答案和隐形图形内容无泄漏的形式证明；主要保证来自题干等价、资源归属和视觉审校。原书已标记的安全相关省略原样保留，不从其他来源补写。
- **输出 PDF**：真实题键数、唯一书签、位置、原题顺序（同页可多题）、内部跳转、坐标及编译日志无重复目标/缺字/未解析引用，并检查内嵌文件与可选内容层；目录锚不误计题。找不到工作簿题锚则拒绝读取 PDF 正文。
- **最后审稿关**：人工看复杂图表、公式缺项、输入输出样例与答案的区别、留白、长题是否分页而非拆成数题，校样页眉页脚等。全量做题本编译必须在普通书校稿结束后单独验收，样张不等于成品。

## 已验证

OS 普通书787题，42道跨页；725独答+62集中表格答案（6表），1幅显式旁排题图。8题样张源体8/8等价，真实PDF8题锚、16书签、21跳转，未发现答案宏、答案锚或答案文字候选及日志问题。独立视觉审阅全部8页。

DS普通书532题（390选择、50应用/简答、63算法、27实验、2课程设计），512独答、20题共享提示例外，9表/提示区；29实验课程设计元数据与真实题边界一致，最新跨页题数据冻结源重新计算。

合成回归13项：正常跨页与合法重复印号、漏续题、重复键、答案混入、答案表泄漏、游离短文本、误接题图、错显示号、孤答、共有提示、代码百分号、严格图附件归属、片段重复输入。均通过。

