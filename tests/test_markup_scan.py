"""Untrusted markup is scanned in linear time, and the scanners still recognise what they should."""
from __future__ import annotations

import time

import pytest

from app.core.files import looks_like_html
from app.imaging import io as imgio

SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">%s</svg>'


def quick(fn, *args, limit: float = 2.0, **kw):
    started = time.perf_counter()
    try:
        return fn(*args, **kw)
    finally:
        assert time.perf_counter() - started < limit, "input-dependent slowdown"


@pytest.mark.parametrize("data", [
    b"<!doctype html><p>x", b"  <HTML lang=en>", b"<!-- a --> <!-- b -->\n<html>", b"<head >", b"<!----><body>"])
def test_html_is_recognised(data):
    assert looks_like_html(data)


@pytest.mark.parametrize("data", [b"", b"plain", b"<!-- open <html>", b"<p>x</p>", b"<htmlx>", b"<!-- a -->x<html>"])
def test_other_text_is_not_html(data):
    assert not looks_like_html(data)


@pytest.mark.parametrize("data", [
    b"<svg>", b"<?xml version='1.0'?>\n<svg xmlns='x'>", b"<!-- a --><!-- b --> <s:svg xmlns:s='x'>",
    b'<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/x.dtd"><svg/>',
    b'<!DOCTYPE svg [<!ENTITY a "b">]> <!-- c --> <svg >', b"\xef\xbb\xbf<svg>"])
def test_svg_is_recognised(data):
    assert imgio.sniff(data) == "svg"


@pytest.mark.parametrize("data", [b"<html><svg>", b"<!-- <svg> ", b"<svgx>", b"<!DOCTYPE svg [ <svg>", b"<!DOCTYPE svg"])
def test_other_markup_is_not_svg(data):
    assert imgio.sniff(data) != "svg"


@pytest.mark.parametrize("data", [
    b"<!---->" * 1100 + b"x", b"<!-- -->\n" * 900, b"<!--" * 2000, b"<" + b" " * 8000,
    b"<!DOCTYPE svg [" + b"] " * 4000, b"<?xml " * 1300])
def test_hostile_heads_are_quick(data):
    assert not quick(looks_like_html, data)
    assert quick(imgio.sniff, data) != "svg"


@pytest.mark.parametrize("attr", ["1" * 60_000 + "x", "1" + " " * 60_000 + "x", "1." * 30_000, "1e" * 30_000])
def test_hostile_lengths_are_quick(attr):
    assert quick(imgio._length, attr) is None


@pytest.mark.parametrize(("value", "want"), [
    ("10", 10), (" 2.5px ", 2.5), (".5in", 48), ("1em", 16), ("1e2", 100), ("-3", None), ("5.", 5), ("x", None)])
def test_lengths_still_parse(value, want):
    got = imgio._length(value)
    assert got == (None if want is None else pytest.approx(want))


@pytest.mark.parametrize("css", [
    "url(" * 50_000, "url(" + " " * 200_000, "url('" + "' " * 100_000, "url(#a" * 40_000, "url(javascript:" * 20_000,
    "@font-face{" * 20_000])
def test_hostile_css_is_quick(css):
    for keep_links in (False, True):
        out = quick(imgio.sanitize_svg, SVG % b"<style>%s</style>" % css.encode(), keep_links=keep_links)
        assert "javascript:" not in out


@pytest.mark.parametrize(("css", "want"), [
    ("fill:url(#g)", "fill:url(#g)"), ("fill:url( '#g' )", "fill:url( '#g' )"), ('a:url("https://x/y.png") b', "a:none b"),
    ("a:url(//x);b:URL(data:x)", "a:none;b:none"), ("a:url(https://x/unclosed", "a:none"), ("no refs", "no refs")])
def test_only_same_document_urls_stay(css, want):
    assert imgio._drop_css_urls(css, active_only=False) == want


def test_script_urls_go_and_links_stay_when_links_are_kept():
    css = "a:url( 'JavaScript:x()');b:url(https://x/y.png)"
    assert imgio._drop_css_urls(css, active_only=True).startswith("a:none")
    assert "https://x/y.png" in imgio._drop_css_urls(css, active_only=True)
