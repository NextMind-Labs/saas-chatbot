import pytest

from app.core.origins import normalize_origin, origin_allowed
from app.core.rate_limit import SlidingWindowLimiter
from app.services.retry import retry_delay


def test_backoff_doubles_and_is_capped():
    assert [retry_delay(n, 30) for n in (1, 2, 3, 4)] == [30, 60, 120, 240]
    assert retry_delay(20, 30) == 900
    assert retry_delay(0, 30) == 30
    assert retry_delay(3, 0) == 0


def test_origin_normalization():
    assert normalize_origin(" HTTPS://Shop.Example.com/ ") == "https://shop.example.com"
    assert normalize_origin("http://localhost:3000") == "http://localhost:3000"
    assert normalize_origin("https://*.example.com") == "https://*.example.com"
    for bad in ["", "shop.com", "javascript:alert(1)", "https://a.com/x", "https://a.com?x=1", "ftp://a.com"]:
        with pytest.raises(ValueError):
            normalize_origin(bad)


def test_origin_matching():
    allowed = ["https://shop.com", "https://*.partner.io", "http://localhost:3000"]
    assert origin_allowed("https://shop.com", allowed)
    assert origin_allowed("HTTPS://SHOP.COM/", allowed)
    assert origin_allowed("https://a.partner.io", allowed)
    assert origin_allowed("http://localhost:3000", allowed)
    assert not origin_allowed("https://evil.com", allowed)
    assert not origin_allowed("https://shop.com.evil.com", allowed)
    assert not origin_allowed("https://partner.io.evil.com", allowed)
    assert not origin_allowed("http://shop.com", allowed)          # scheme matters
    assert origin_allowed("https://anything.com", None)            # no list => any
    assert origin_allowed("https://anything.com", [])
    assert origin_allowed(None, allowed)                           # no Origin header


def test_sliding_window_limiter():
    lim = SlidingWindowLimiter()
    assert lim.check("k", 3, 60, now=0) == (True, 0.0)
    assert lim.check("k", 3, 60, now=1)[0]
    assert lim.check("k", 3, 60, now=2)[0]
    allowed, retry = lim.check("k", 3, 60, now=3)
    assert not allowed and retry == pytest.approx(57)
    assert lim.check("other", 3, 60, now=3)[0]                     # keys are independent
    assert lim.check("k", 3, 60, now=61)[0]                        # window slid past the first hit
    assert lim.check("k", 0, 60, now=0)[0]                         # 0 => unlimited
