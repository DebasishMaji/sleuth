from sleuth.fetch import html_to_text

_HTML = """
<html>
  <head>
    <title>  Sample Article  </title>
    <style>.x { color: red; }</style>
    <script>var a = 1;</script>
  </head>
  <body>
    <nav>skip me</nav>
    <h1>Main Heading</h1>
    <p>First paragraph with <b>bold</b> text.</p>
    <p>Second   paragraph   with   spaces.</p>
    <footer>footer noise</footer>
  </body>
</html>
"""


def test_title_extracted():
    title, _ = html_to_text(_HTML)
    assert title == "Sample Article"


def test_body_text_extracted():
    _, text = html_to_text(_HTML)
    assert "Main Heading" in text
    assert "First paragraph with bold text." in text
    assert "Second paragraph with spaces." in text


def test_script_style_removed():
    _, text = html_to_text(_HTML)
    assert "color: red" not in text
    assert "var a" not in text


def test_nav_footer_removed():
    _, text = html_to_text(_HTML)
    assert "skip me" not in text
    assert "footer noise" not in text
