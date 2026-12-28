from tools.subtitle.subtitle_gen import SubtitleGen, _plain_srt


def test_dialogue_preserves_other_markup_and_converts_two_digit_sets():
    assert _plain_srt("<B><i>A\n<U>١۲</U></i></b> <title>٣</title>") == "A\n12 <title>3</title>"
    assert _plain_srt("<ruby>東<rp>(</rp><rt>とう</rt><rp>)</rp></ruby><ruby>京<rt>きょう</rt></ruby>") == "東京"
    assert _plain_srt("٠١٢٣٤٥٦٧٨٩ ۰۱۲۳۴۵۶۷۸۹ ００") == "0123456789 0123456789 ００"


def test_plain_srt_after_segmentation(tmp_path):
    def export(text, fmt):
        path = tmp_path / ("out." + fmt)
        result = SubtitleGen().execute(dict(segments=[
            dict(start=0., end=1., text=text),
            dict(start=1., end=2.5, text="Alpha-2"),
        ], format=fmt, output_path=str(path)))
        assert result.success, result.error
        return path.read_text()

    text = "<ruby>東京<rt>とうきょう</rt></ruby>"
    assert export(text,"srt").strip() == "1\n00:00:00,000 --> 00:00:02,500\n東京 Alpha-2"
    assert "٣" in export("٣","vtt")
