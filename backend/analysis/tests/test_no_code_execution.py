import json

from analysis.services.runner import run_analysis
from projects.services.sources import ProjectSource


def test_analysis_never_executes_imported_code(tmp_path):
    marker = tmp_path / "executed.txt"
    marker_literal = json.dumps(str(marker))

    python_content = (
        "import pathlib\n"
        f"pathlib.Path({marker_literal}).write_text('pwned')\n"
        "eval(\"open('second-marker', 'w').write('pwned')\")\n"
    )
    javascript_content = (
        'const fs = require("fs");\n'
        f"fs.writeFileSync({marker_literal}, 'pwned');\n"
        'eval("require(\\"fs\\").writeFileSync(\\"third-marker\\", \\"pwned\\")");\n'
    )

    result = run_analysis(
        [
            ProjectSource(path="app.py", language="python", content=python_content),
            ProjectSource(path="app.js", language="javascript", content=javascript_content),
        ]
    )

    assert result.findings
    assert not marker.exists()
    assert not (tmp_path / "second-marker").exists()
    assert not (tmp_path / "third-marker").exists()
