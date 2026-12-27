"""Synthetic regression cases only; no source scans or copied textbook text."""
import tempfile, unittest
from pathlib import Path
from audit_workbook import audit,source_records,inspect_source,normalize,strip_attachment,uncomment,expand_snippets

P1=r"""\begin{question}{ose.p1.c01.choice.001}{choice}%
Given A and B.
\OSEPage{2}
"""
P2=r"""
Option C. Option D.
\end{question}%
\begin{question}{ose.p1.c02.choice.001}{choice}%
Independent question, same printed number.
\end{question}%
\begin{questionfigure}{ose.p1.c01.choice.001}%
\input{pages/figures/synthetic}
\end{questionfigure}%
\begin{answer}{ose.p1.c01.choice.001}{choice}%
Synthetic answer 1.
\end{answer}%
\begin{answerkey}{ose.p1.c02.choice}%
\OSEAnswerCell{ose.p1.c02.choice.001}{D}
\end{answerkey}%
% \begin{question}{ignored.comment}{choice}
"""
K1="ose.p1.c01.choice.001"; K2="ose.p1.c02.choice.001"
GOOD=r"""\documentclass{book}
\begin{document}
\WBChapter{ose.p1.c01}{First}
\WBSection{ose.p1.c01.choice}{Choice}
\begin{wbproblem}{ose.p1.c01.choice.001}{choice}{1.}
Given A and B.
Option C. Option D.
\begin{center}\input{pages/figures/synthetic}\end{center}
\end{wbproblem}
\WBChapter{ose.p1.c02}{Second}
\begin{wbproblem}{ose.p1.c02.choice.001}{choice}{1.}
Independent question, same printed number.
\end{wbproblem}
\end{document}
"""

class AuditTest(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name)
        self.pages=self.root/"pages";(self.pages/"figures").mkdir(parents=True)
        (self.pages/"p001.tex").write_text(P1,encoding="utf-8")
        (self.pages/"p002.tex").write_text(P2,encoding="utf-8")
        (self.pages/"figures/synthetic.tex").write_text("synthetic vector",encoding="utf-8")
        self.gen=self.root/"compiled.tex"
    def tearDown(self):self.t.cleanup()
    def check(self,body):
        self.gen.write_text(body,encoding="utf-8")
        return audit(self.root,"os",self.gen,expected=[K1,K2])
    def test_good(self):
        r=self.check(GOOD)
        self.assertEqual(r["source"]["cross_folio_questions"],1)
        self.assertEqual(r["source"]["detached_figures"],1)
        self.assertEqual(r["source"]["answer_table_cells"],1)
        self.assertEqual(r["exact_normalized_matches"],2)
        self.assertFalse(r["failures"]);self.assertFalse(r["review_required"])
    def test_lost_continuation(self):
        r=self.check(GOOD.replace("Option C. Option D.",""))
        self.assertIn("source/body content mismatch "+K1,r["failures"])
    def test_duplicate_key(self):
        r=self.check(GOOD.replace(K2,K1));self.assertTrue(any("key sequence" in x for x in r["failures"]))
    def test_injected_plain_answer_inside_block(self):
        r=self.check(GOOD.replace("Option C. Option D.","Option C. Option D. Synthetic answer 1."))
        self.assertTrue(any("content mismatch" in x for x in r["failures"]))
    def test_answer_macro_and_group_table(self):
        r=self.check(GOOD.replace(r"\end{document}",r"\begin{answerkey}{ose.p1.c02.choice}\OSEAnswerCell{ose.p1.c02.choice.001}{D}\end{answerkey}\end{document}"))
        self.assertTrue(any("answer role" in x for x in r["failures"]))
    def test_free_content_outside(self):
        r=self.check(GOOD.replace(r"\end{document}",r"Concealed short free text. \end{document}"))
        self.assertTrue(r["review_required"])
    def test_misattached_figure(self):
        r=self.check(GOOD.replace(r"\begin{center}\input{pages/figures/synthetic}\end{center}","").replace("Independent question, same printed number.",r"Independent question, same printed number.\input{pages/figures/synthetic}"))
        self.assertEqual(r["exact_normalized_matches"],0)
    def test_display_number_mismatch(self):
        r=self.check(GOOD.replace("{choice}{1.}","{choice}{2.}",1))
        self.assertIn("displayed original number mismatch "+K1,r["failures"])
    def test_orphan_answer(self):
        (self.pages/"p002.tex").write_text(P2.replace(r"\OSEAnswerCell{ose.p1.c02.choice.001}",r"\OSEAnswerCell{ose.p1.c99.choice.001}"),encoding="utf-8")
        r=audit(self.root,"os")
        self.assertTrue(any("orphan" in x for x in r["failures"]))
    def test_shared_hint_exception(self):
        p=self.pages/"p001.tex";p.write_text(r"\begin{question}{lab.1.1}{experiment}Task\end{question}",encoding="utf-8")
        (self.pages/"p002.tex").write_text(r"\begin{answerkey}{lab.1}Shared hint\end{answerkey}",encoding="utf-8")
        r=audit(self.root,"ds")
        self.assertEqual(r["source"]["shared_hint_tasks"],1)
        self.assertFalse(r["failures"])
    def test_verbatim_and_comment(self):
        s=r"""\begin{DSCode}
int x=9%2; // \end{question}
\end{DSCode}
"""
        self.assertIn("9%2",uncomment(s))
        self.assertNotEqual(normalize(s,"ds"),normalize(s.replace("9%2","9%3"),"ds"))
    def test_mapped_figure_exact(self):
        s=r"\par\smallskip{\centering\input{assets/f617.tex}\par}\DSCaption{fig.6.17}{Caption}"
        rest,ok=strip_attachment(s,"assets/f617.tex","fig.6.17","Caption")
        self.assertTrue(ok);self.assertFalse(rest.strip())
        self.assertFalse(strip_attachment(s,"assets/f618.tex","fig.6.17","Caption")[1])
    def test_snippet_expansion(self):
        path=self.root/"workbook-snippets";path.mkdir()
        (path/"q.1.tex").write_text("SNIPPET",encoding="utf-8")
        self.assertEqual(expand_snippets(r"\input{workbook-snippets/q.1}",self.root),"SNIPPET")
        with self.assertRaises(ValueError):
            expand_snippets(r"\input{workbook-snippets/q.1}\input{workbook-snippets/q.1}",self.root)

if __name__=="__main__":unittest.main(verbosity=2)
