import os
import tempfile

# 测试期间把数据库目录隔离到临时目录，避免污染仓库 data/db
os.environ.setdefault('SPORTRUN_DB_DIR', tempfile.mkdtemp(prefix='sportrun-db-test-'))
