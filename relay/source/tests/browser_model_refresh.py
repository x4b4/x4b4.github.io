"""Local model discovery must never silently invalidate approved work."""
from playwright.sync_api import expect


def exercise(page, url, touch=False):
    models = {"available": True, "models": ["demo-a:1b", "demo-b:1b"], "default": "demo-b:1b"}
    payloads = []
    pending = []
    hold = False
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    def list_models(route):
        if hold:
            pending.append(route)
        else:
            route.fulfill(json=models)
    def analyze(route):
        payload = route.request.post_data_json
        payloads.append(payload.copy())
        # Use Relay's real deterministic planner for this fictional ticket;
        # the synthetic model list does not require a live Ollama server.
        payload["mode"] = "offline"
        payload.pop("model", None)
        route.fulfill(response=route.fetch(post_data=payload))
    page.route("**/api/models", list_models)
    page.route("**/api/analyze", analyze)
    page.goto(url)
    expect(page.locator("#queueCount")).to_have_text("20")
    def activate(node):
        if touch:
            node.tap()
        else:
            node.focus()
            page.keyboard.press("Enter")
    def open_engine():
        summary = page.locator(".engine-settings summary")
        if not summary.evaluate("el => el.parentElement.open"):
            activate(summary)
    open_engine()
    page.locator("#mode").select_option("ollama")
    expect(page.locator("#modelStatus")).to_contain_text("2 installed")
    model = page.locator("#localModel")
    expect(model).to_have_value("")
    expect(model.locator('option[value=""]')).to_have_text("Default (demo-b:1b)")
    model.select_option("demo-b:1b")
    activate(page.locator("#analyze"))
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    assert payloads[-1]["model"] == "demo-b:1b"
    page.locator("#draft").fill("A fictional reviewed reply")
    page.locator("#reviewCheck").check()
    activate(page.locator("#markReview"))
    expect(page.locator("#copyReply")).to_be_enabled()
    # An explicit refresh is still running when another ticket selects Local AI.
    # Both need the same discovery result; the original approval must stay intact.
    hold = True
    open_engine()
    activate(page.locator("#refreshModels"))
    expect(page.locator("#modelStatus")).to_contain_text("Checking Ollama")
    for _ in range(50):
        if pending:
            break
        page.wait_for_timeout(20)
    assert len(pending) == 1
    if page.locator("#queueBody").get_attribute("data-collapsed") == "true":
        activate(page.locator("#queueToggle"))
    activate(page.locator('[data-ticket-id="HD-2402"]'))
    open_engine()
    page.locator("#mode").select_option("ollama")
    page.wait_for_timeout(100)
    expect(page.locator("#refreshModels")).to_be_disabled()
    assert len(pending) == 1, "the model discovery is shared"
    pending.pop().fulfill(json=models)
    expect(page.locator("#modelStatus")).to_contain_text("2 installed")
    expect(page.locator("#refreshModels")).to_be_enabled()
    assert model.input_value() == ""
    if page.locator("#queueBody").get_attribute("data-collapsed") == "true":
        activate(page.locator("#queueToggle"))
    activate(page.locator('[data-ticket-id="HD-2401"]'))
    open_engine()
    expect(model).to_have_value("demo-b:1b")
    expect(page.locator("#draft")).to_have_value("A fictional reviewed reply")
    expect(page.locator("#copyReply")).to_be_enabled()
    assert len(payloads) == 1
    hold = False
    # The selected model disappears. Keep the exact plan, reply and review.
    models.update(models=["demo-a:1b"], default="demo-a:1b")
    open_engine()
    activate(page.locator("#refreshModels"))
    expect(page.locator("#modelStatus")).to_contain_text("1 installed")
    expect(model).to_have_value("demo-b:1b")
    expect(model.locator('option[value="demo-b:1b"]')).to_have_text("demo-b:1b (not listed)")
    expect(page.locator("#draft")).to_have_value("A fictional reviewed reply")
    expect(page.locator("#copyReply")).to_be_enabled()
    assert len(payloads) == 1
    # Discovery not available: the explicit choice remains visible.
    models.update(available=False, models=[], default="demo-a:1b")
    activate(page.locator("#refreshModels"))
    expect(page.locator("#modelStatus")).to_contain_text("Ollama is not running")
    expect(model).to_have_value("demo-b:1b")
    expect(page.locator("#copyReply")).to_be_enabled()
    # Picking a different engine really is an edit and requires a fresh review.
    models.update(available=True, models=["demo-a:1b"], default="demo-a:1b")
    activate(page.locator("#refreshModels"))
    expect(page.locator("#modelStatus")).to_contain_text("1 installed")
    model.select_option("")
    expect(page.locator("#analysisStatus")).to_have_text("READY")
    expect(page.locator("#draft")).to_have_count(0)
    activate(page.locator("#analyze"))
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    assert "model" not in payloads[-1]
    expect(page.locator("#draft")).to_have_value("A fictional reviewed reply")
    expect(page.locator("#copyReply")).to_be_disabled()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    page.unroute("**/api/models", list_models)
    page.unroute("**/api/analyze", analyze)
