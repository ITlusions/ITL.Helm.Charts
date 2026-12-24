"""HTML for the setup page. Rendered with autoescaping."""

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Actions runner setup</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 640px; margin: 2rem auto; padding: 0 1rem; color: #222; }
    button, a.button { display: inline-block; padding: 0.6rem 1.2rem; font-size: 1rem; cursor: pointer;
      border: 1px solid #888; border-radius: 4px; background: #f4f4f4; color: #222; text-decoration: none; }
  </style>
</head>
<body>
  <h1>Actions runners for {{ org }}</h1>
  {% if error %}<p><strong>{{ error }}</strong></p>{% endif %}
  {% if state == "configured" %}
    <p>Setup is complete. The runner credentials are stored and the controller registers runners by itself.</p>
  {% elif state == "created" %}
    <p>The GitHub App exists but is not installed on {{ org }} yet.</p>
    <p><a class="button" href="{{ install_url }}">Install the App</a></p>
    <p>An organization owner has to approve this. Reload this page after an approval.</p>
  {% elif state == "empty" %}
    <p>Creates a GitHub App with the permission <code>Self-hosted runners: read and write</code>,
       installs it on {{ org }} and stores its credentials for the runners.</p>
    <p>On GitHub you confirm twice: <em>Create</em> and <em>Install</em>.</p>
    <form method="post" action="https://github.com/organizations/{{ org }}/settings/apps/new?state={{ csrf }}">
      <input type="hidden" name="manifest" value="{{ manifest }}">
      <button type="submit">Set up the runners</button>
    </form>
  {% endif %}
</body>
</html>
"""
