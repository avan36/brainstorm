import unittest
from types import SimpleNamespace

from mitral import brief as briefs


def pdf(*pages: str) -> bytes:
    """A minimal but structurally valid PDF, one text line per page.

    Hand-rolled rather than generated: the test suite has no PDF writer, and
    depending on one to check the reader would be testing the wrong thing.
    """
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)  # 1-based object number

    catalog, pages_obj = 1, 2  # reserved below so kids can reference the parent
    objects.append(b"")  # 1: catalog, filled in last
    objects.append(b"")  # 2: page tree, filled in last
    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    kids = []
    for text in pages:
        escaped = text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
        stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode()
        content = add(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
        kids.append(add(
            b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 612 792] "
            b"/Contents %d 0 R /Resources << /Font << /F1 %d 0 R >> >> >>"
            % (pages_obj, content, font)
        ))

    objects[catalog - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % pages_obj
    objects[pages_obj - 1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (
        b" ".join(b"%d 0 R" % k for k in kids), len(kids),
    )

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1, catalog, xref,
    )
    return bytes(out)


class ReadPdfTests(unittest.TestCase):
    def test_reads_text_from_every_page(self):
        doc = briefs.read_pdf(pdf("Evening usage is 11%.", "Overtime is the constraint."), "b.pdf")
        self.assertEqual((doc.pages, doc.total_pages), (2, 2))
        self.assertIn("Evening usage is 11%.", doc.text)
        self.assertIn("Overtime is the constraint.", doc.text)
        self.assertFalse(doc.truncated)

    def test_a_scan_is_refused_with_something_actionable(self):
        # No text operators at all: what a photographed page actually looks like.
        with self.assertRaises(ValueError) as caught:
            briefs.read_pdf(pdf(""), "scan.pdf")
        self.assertIn("scan", str(caught.exception))

    def test_junk_is_a_value_error_not_a_crash(self):
        for data, label in [(b"", "empty"), (b"definitely not a pdf", "garbage")]:
            with self.subTest(label), self.assertRaises(ValueError):
                briefs.read_pdf(data, "x.pdf")

    def test_oversized_upload_is_refused_before_parsing(self):
        with self.assertRaises(ValueError) as caught:
            briefs.read_pdf(b"%PDF-1.4" + b"\0" * briefs.MAX_BYTES, "big.pdf")
        self.assertIn("MB", str(caught.exception))

    def test_long_briefs_are_capped_and_say_so(self):
        doc = briefs.read_pdf(pdf(*["word " * 200] * 40), "long.pdf")
        self.assertTrue(doc.truncated)
        self.assertLessEqual(len(doc.text), briefs.MAX_CHARS + 200)
        self.assertIn("continues past this point", doc.text)

    def test_words_broken_across_lines_are_rejoined(self):
        # Left alone, agents quote "infrastruc- ture" back at each other.
        self.assertEqual(briefs._tidy("infrastruc-\nture is old"), "infrastructure is old")


class RenderTests(unittest.TestCase):
    def doc(self, **over):
        return briefs.Brief(**{
            "filename": "b.pdf", "pages": 2, "total_pages": 2,
            "text": "Evening usage is 11%.", "truncated": False, **over,
        })

    def test_render_names_the_file_and_carries_the_text(self):
        out = briefs.render(self.doc())
        self.assertIn('"b.pdf"', out)
        self.assertIn("2 pages", out)
        self.assertIn("Evening usage is 11%.", out)

    def test_render_admits_when_pages_were_dropped(self):
        self.assertIn("first 2 of 9 pages", briefs.render(self.doc(total_pages=9)))

    def test_excerpt_is_short_enough_to_cast_with(self):
        long = self.doc(text="x" * (briefs.EXCERPT_CHARS * 3))
        self.assertLess(len(briefs.excerpt(long)), briefs.EXCERPT_CHARS + 200)


class ParseTests(unittest.TestCase):
    def test_nothing_attached_is_not_an_error(self):
        self.assertIsNone(briefs.parse(None))
        self.assertIsNone(briefs.parse({}))

    def test_a_bad_shape_is_a_value_error(self):
        for payload in [{"filename": "b.pdf"}, {"filename": "b.pdf", "pages": 1,
                                                "total_pages": 1, "text": "x" * 80_000}]:
            with self.subTest(payload=list(payload)), self.assertRaises(ValueError):
                briefs.parse(payload)


class BriefInContextTests(unittest.TestCase):
    """The load-bearing bit: a brief has to be in front of every agent on every
    turn, and a run without one must leave no trace of the feature."""

    def meeting(self, brief=None):
        from mitral.meeting import Meeting

        cast = [SimpleNamespace(name="Builder"), SimpleNamespace(name="Skeptic")]
        return Meeting(
            "evening library hours", cast,
            turn_fn=lambda _persona, _context: {},
            vote_fn=lambda _persona, _question: True,
            working_rooms=False, brief=brief,
        )

    def contexts(self, meeting):
        """The zeroth turn and an ordinary turn — two separate render paths."""
        agent = meeting.agents["Builder"]
        meeting.zeroth_turn = True
        zeroth = meeting._render_context(agent)
        meeting.zeroth_turn = False
        return zeroth, meeting._render_context(agent)

    def test_the_brief_is_in_front_of_them_on_every_turn(self):
        doc = briefs.read_pdf(pdf("Overtime is the binding constraint."), "b.pdf")
        for label, context in zip(("zeroth", "ordinary"), self.contexts(self.meeting(briefs.render(doc)))):
            with self.subTest(turn=label):
                self.assertIn("THE BRIEF ON THE TABLE", context)
                self.assertIn("Overtime is the binding constraint.", context)

    def test_a_run_without_one_never_mentions_a_brief(self):
        # Matched on the markers, not the word: the zeroth-turn prompt has always
        # told panellists to "speak briefly".
        for label, context in zip(("zeroth", "ordinary"), self.contexts(self.meeting())):
            with self.subTest(turn=label):
                self.assertNotIn("THE BRIEF ON THE TABLE", context)
                self.assertNotIn("begin brief", context)


if __name__ == "__main__":
    unittest.main()
