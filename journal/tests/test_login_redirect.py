"""Login ?next= redirect tests.

Banking-grade: the next-URL is hostile-input-shaped. Must validate.
Open-redirect bugs let attackers craft phishing links pointing at our
domain that bounce to attacker-controlled URLs after login.
"""

import pytest
from django.test import Client

from journal.tests.factories import TrackerUserFactory

pytestmark = pytest.mark.django_db


def test_anonymous_request_redirects_to_login_with_next():
    client = Client()
    resp = client.get('/plans/')
    assert resp.status_code == 302
    assert resp.url.startswith('/login/')
    assert 'next=' in resp.url
    assert '%2Fplans%2F' in resp.url or 'next=/plans/' in resp.url


def test_login_with_valid_next_returns_user_to_intended_page():
    TrackerUserFactory(username='alice')
    client = Client()
    resp = client.post('/login/?next=/plans/', {'username': 'alice', 'next': '/plans/'})
    assert resp.status_code == 302
    assert resp.url == '/plans/'


def test_login_with_no_next_lands_on_dashboard():
    TrackerUserFactory(username='alice')
    client = Client()
    resp = client.post('/login/', {'username': 'alice'})
    assert resp.status_code == 302
    assert resp.url == '/'


def test_open_redirect_to_external_host_rejected():
    """Hostile next= pointing at attacker.com must be ignored."""
    TrackerUserFactory(username='alice')
    client = Client()
    resp = client.post('/login/?next=http://evil.com/steal',
                       {'username': 'alice', 'next': 'http://evil.com/steal'})
    assert resp.status_code == 302
    # Must fall back to dashboard, never bounce to evil.com.
    assert resp.url == '/'


def test_open_redirect_protocol_relative_url_rejected():
    """`//evil.com/path` is protocol-relative and counts as external."""
    TrackerUserFactory(username='alice')
    client = Client()
    resp = client.post('/login/?next=//evil.com/path',
                       {'username': 'alice', 'next': '//evil.com/path'})
    assert resp.status_code == 302
    assert resp.url == '/'


def test_create_new_user_with_next_returns_to_intended_page():
    client = Client()
    resp = client.post('/login/?next=/templates/',
                       {'username': 'newuser', 'next': '/templates/'})
    assert resp.status_code == 302
    assert resp.url == '/templates/'


def test_login_page_renders_with_next_param():
    """GET /login/?next=/plans/ should include the next param in the form."""
    client = Client()
    resp = client.get('/login/?next=/plans/')
    assert resp.status_code == 200
    assert b'value="/plans/"' in resp.content


def test_anonymous_dashboard_redirect_preserves_path():
    client = Client()
    resp = client.get('/day/2026-05-23/')
    assert resp.status_code == 302
    assert 'next=' in resp.url
    # The path /day/2026-05-23/ must be encoded in next=
    assert '/day/2026-05-23' in resp.url or '%2Fday%2F2026-05-23' in resp.url
