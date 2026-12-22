import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
def run(tmp_path, post, refs):
    p, r = tmp_path / "post.md", tmp_path / "refs.csv"
    p.write_text(post); r.write_text(refs)
    return subprocess.run([sys.executable, str(ROOT / "tools/check_post_figures.py"), str(p), str(r)], capture_output=True, text=True)
def test_all_figures_listed(tmp_path):
    res = run(tmp_path, "INSIGHT No.006: price fell 37% in 2026.", "figure,source,url\n37,Example,https://example.org\n")
    assert res.returncode == 0
def test_unlisted_figure_fails(tmp_path):
    res = run(tmp_path, "Price fell 37% to 12.5 dollars.", "figure,source,url\n37,Example,https://example.org\n")
    assert res.returncode == 1 and "12.5" in res.stdout
def test_reference_needs_https(tmp_path):
    res = run(tmp_path, "Price fell 37%.", "figure,source,url\n37,Example,http://example.org\n")
    assert res.returncode == 2
