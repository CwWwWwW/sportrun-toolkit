import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'src'))

from sportrun.launcher import main  # noqa: E402

raise SystemExit(main(sys.argv[1:]))
