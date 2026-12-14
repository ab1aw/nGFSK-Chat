"""Verify the delivery ZIP's own full-member SHA-256 manifest."""
import sys,zipfile,json,hashlib
with zipfile.ZipFile(sys.argv[1]) as z:
    assert z.testzip() is None, 'CRC failure'
    m=json.loads(z.read('SHA256_MANIFEST.json'))
    names=[i.filename for i in z.infolist() if not i.is_dir()]
    assert len(names)==len(set(names)), 'Duplicate paths'
    assert set(m)==set(names)-{'SHA256_MANIFEST.json'}, 'Manifest coverage mismatch'
    for n,h in m.items():
        assert hashlib.sha256(z.read(n)).hexdigest()==h,n
    print(f'PASS: {len(m)} hashed files; ZIP CRCs verified')
