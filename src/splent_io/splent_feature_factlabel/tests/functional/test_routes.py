"""Functional tests for splent_feature_factlabel: the label route and its
panel in the file workbench."""

PIZZA = "features\n    Pizza\n        optional\n            Cheese\n"


def _name(label):
    """The model name of a fact label: its metadata section is a list."""
    return next(e["value"] for e in label["metadata"] if e["name"] == "Name")


def _panel_key(test_client):
    """The key of the file's panel in this app, as hubfile names it."""
    from splent_io.splent_feature_hubfile.hooks import workbench_panel

    with test_client.application.app_context():
        return workbench_panel()["key"]


def _file(test_client, make_user, make_dataset, make_hubfile, doi="10.1234/test1"):
    with test_client.application.app_context():
        return make_hubfile(
            make_dataset(make_user(), doi=doi), name="pizza.uvl", content=PIZZA
        ).id


def test_view_factlabel_returns_404_for_an_unknown_file(test_client):
    assert test_client.get("/factlabel/view/999").status_code == 404


def test_view_factlabel_returns_the_label(
    test_client, make_user, make_dataset, make_hubfile
):
    file_id = _file(test_client, make_user, make_dataset, make_hubfile)

    response = test_client.get(f"/factlabel/view/{file_id}")

    data = response.get_json()
    assert data["success"] is True
    assert _name(data["content"]) == "pizza.uvl"
    assert "view_cookie=" in response.headers["Set-Cookie"]


def test_the_label_of_a_local_file_is_for_its_owner(
    test_client, make_user, make_dataset, make_hubfile, login
):
    file_id = _file(test_client, make_user, make_dataset, make_hubfile, doi=None)

    # Not there for anyone else, so the id says nothing (DS-2).
    assert test_client.get(f"/factlabel/view/{file_id}").status_code == 404
    login()
    assert test_client.get(f"/factlabel/view/{file_id}").status_code == 200


def test_the_workbench_shows_the_panel(
    test_client, make_user, make_dataset, make_hubfile
):
    file_id = _file(test_client, make_user, make_dataset, make_hubfile)

    body = test_client.get("/doi/10.1234/test1/").data.decode()
    content = test_client.get(f"/hubfiles/{file_id}/workbench-content").get_json()

    assert 'data-panel-key="factlabel"' in body
    # Beside the file's panel, whose key is its one file type's (uvl in a
    # hub of UVL models, hubfile's default in an app without uvl).
    assert f'class="col-lg-7 col-12 workbench-{_panel_key(test_client)}-row"' in body
    assert 'id="metricModal"' in body
    assert "factlabel.bundle.js" in body and "factlabel.css" in body
    # d3 and the title's face ship with the bundle (SD-01), from no CDN.
    assert "cdn.jsdelivr.net" not in body and "fonts.googleapis.com" not in body
    assert content["factlabel_ready"] is True
    assert _name(content["factlabel"]) == "pizza.uvl"
    assert content["factlabel_external_url"].startswith(
        "https://fmfactlabel.github.io/app/?file="
    )


def test_the_panel_shows_the_feature_s_own_logo(
    test_client, make_user, make_dataset, make_hubfile
):
    _file(test_client, make_user, make_dataset, make_hubfile)
    logo = "/factlabel/vendor/fmfactlabel/factlabel_logo.svg"

    body = test_client.get("/doi/10.1234/test1/").data.decode()
    response = test_client.get(logo)

    assert body.count(f'src="{logo}') == 2  # the header and "Open with"
    assert "media/logos/factlabel_logo.svg" not in body
    assert response.status_code == 200
    assert response.mimetype == "image/svg+xml"


def test_the_panel_s_icon_buttons_say_what_they_do(
    test_client, make_user, make_dataset, make_hubfile
):
    _file(test_client, make_user, make_dataset, make_hubfile)

    body = test_client.get("/doi/10.1234/test1/").data.decode()

    for label in ("Collapse / expand", "Display options", "Download SVG"):
        assert f'aria-label="{label}"' in body
    for icon in ("chevron-down", "settings", "download", "copy"):
        assert f'data-feather="{icon}"' in body
    assert 'class="btn-close" data-bs-dismiss="modal" aria-label="Close"' in body
    assert 'id="copyButton"' in body and "btn-outline-primary" in body


def test_no_scripts_without_files(test_client, make_user, make_dataset):
    with test_client.application.app_context():
        make_dataset(make_user())

    body = test_client.get("/doi/10.1234/test1/").data.decode()

    assert "factlabel.bundle.js" not in body
