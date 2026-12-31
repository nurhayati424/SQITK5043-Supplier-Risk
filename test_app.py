from streamlit.testing.v1 import AppTest
from pathlib import Path
a=AppTest.from_file(str(Path(__file__).with_name('app.py')),default_timeout=60).run()
assert not a.exception and not a.error
for page in a.radio[0].options:
    a.radio[0].set_value(page).run()
    assert not a.exception and not a.error, page
    print('Passed',page,[m.value for m in a.metric])
    if page in ['Supplier analysis','PPV & markets']:
        for opt in a.selectbox[0].options:
            a.selectbox[0].select(opt).run()
            assert not a.exception and not a.error, opt
