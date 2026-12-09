"""Working directory for the Grok Bot pipeline scripts (repo-relative, no box paths).

Importing this module switches into WORK = $BM_WORKDIR, or <repo>/work/ when unset, and creates WORK/raw.
The pipeline reads and writes raw/, bookmarks.json, state.json, analysis.json and canvas_data/ there. <repo>/work/ is git-ignored.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORK = os.environ.get('BM_WORKDIR') or os.path.join(ROOT, 'work')
os.makedirs(os.path.join(WORK, 'raw'), exist_ok=True)
os.chdir(WORK)
