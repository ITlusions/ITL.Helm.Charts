# ITlusions Keycloak Themes Guide

This guide explains how to add and use custom themes with your Keycloak operator deployment.

## Available Themes

### 1. NL Design System Theme
- **Theme Name**: `nl-design-system`
- **Source**: MinBZK/keycloak-theme
- **Style**: Dutch government design system
- **Use Case**: Government/public sector applications

### 2. ITlusions Custom Theme  
- **Theme Name**: `itlusions`
- **Style**: Based on ITlusions.nl branding
- **Colors**: Modern blue/slate palette
- **Use Case**: ITlusions corporate applications

## Theme Installation

Your Keycloak deployment is configured with init containers that automatically download themes. The configuration in `tenants/itlkc01.yaml` includes:

```yaml
initContainers:
  - name: theme-downloader
    image: curlimages/curl:8.4.0
    # Downloads themes to /opt/keycloak/providers/
```

## How to Apply Themes

### Method 1: Admin Console (Recommended)

1. **Login to Admin Console**:
   ```
   https://your-keycloak-domain/auth/admin/
   ```

2. **Navigate to Realm Settings**:
   - Select your realm
   - Go to "Themes" tab

3. **Apply Theme**:
   - **Login Theme**: Choose `itlusions` or `nl-design-system`
   - **Account Theme**: Choose `itlusions` or `nl-design-system`
   - **Welcome Theme**: Choose `itlusions` or `nl-design-system`
   - **Email Theme**: Choose `base` (or customize later)

4. **Save Settings**

### Method 2: Realm Configuration

Add theme configuration to your realm JSON:

```json
{
  "realm": "your-realm",
  "loginTheme": "itlusions",
  "accountTheme": "itlusions",
  "adminTheme": "base",
  "emailTheme": "base",
  "welcomeTheme": "itlusions"
}
```

### Method 3: Environment Variables

Set default themes via environment variables in your Keycloak deployment:

```yaml
env:
  - name: KC_SPI_THEME_DEFAULT
    value: "itlusions"
```

## Theme Customization

### ITlusions Theme Features

- **Modern Design**: Clean, professional appearance
- **Responsive**: Works on desktop, tablet, and mobile
- **Accessibility**: WCAG 2.1 compliant
- **Brand Colors**: ITlusions blue/slate palette
- **Typography**: Inter font family
- **Components**: Custom buttons, forms, alerts

### Color Palette

```css
:root {
  --itl-primary: #2563eb;        /* Blue primary */
  --itl-primary-dark: #1d4ed8;   /* Darker blue */
  --itl-accent: #10b981;         /* Emerald green */
  --itl-error: #dc2626;          /* Error red */
  --itl-success: #059669;        /* Success green */
}
```

### Customizing Messages

The themes support both English and Dutch. Messages are in:
- `theme/itlusions/login/messages/messages_en.properties`
- `theme/itlusions/login/messages/messages_nl.properties`

Example customization:
```properties
# Custom welcome message
loginWelcomeMessage=Welcome to ITlusions Authentication Portal
welcomeMessage=Empowering Your DevOps Transformation
```

## Building Custom Themes

### 1. Theme Structure

```
theme/
└── your-theme-name/
    ├── login/
    │   ├── theme.properties
    │   ├── template.ftl
    │   ├── login.ftl
    │   ├── register.ftl
    │   ├── messages/
    │   │   ├── messages_en.properties
    │   │   └── messages_nl.properties
    │   └── resources/
    │       ├── css/
    │       │   └── login.css
    │       └── img/
    ├── account/
    │   └── theme.properties
    └── welcome/
        ├── theme.properties
        └── index.ftl
```

### 2. Building Themes

Use the provided PowerShell script:

```powershell
.\build-themes.ps1
```

This creates:
- `keycloak-nl-design-system.jar` (32KB)
- `keycloak-itlusions-theme.jar` (11KB)  
- `keycloak-combined-themes.jar` (44KB)

### 3. Hosting Themes

To use the ITlusions theme, host the JAR file and update the init container:

```yaml
# Replace in tenants/itlkc01.yaml
curl -L -f https://your-hosting-url/keycloak-itlusions-theme.jar \
  -o /opt/keycloak/providers/keycloak-itlusions-theme.jar
```

Options for hosting:
- **GitHub Releases**: Upload JAR to repository releases
- **Azure Blob Storage**: Upload and get public URL
- **Internal Web Server**: Host on company infrastructure
- **Container Registry**: Include in custom Keycloak image

## Theme Development

### Template Files (FreeMarker)

Key templates to customize:

1. **template.ftl** - Base layout
2. **login.ftl** - Login form
3. **register.ftl** - Registration form
4. **login-reset-password.ftl** - Password reset

### CSS Customization

Main stylesheet: `resources/css/login.css`

Use CSS custom properties for easy theming:
```css
:root {
  --your-primary: #your-color;
  --your-secondary: #your-color;
}
```

### Properties Configuration

In `theme.properties`:
```properties
parent=base
styles=css/login.css
organizationName=Your Company
kcBodyClass=your-theme-class
```

## Troubleshooting

### Theme Not Appearing

1. **Check JAR Location**:
   ```bash
   kubectl exec deployment/keycloak -- ls -la /opt/keycloak/providers/
   ```

2. **Verify Theme Installation**:
   ```bash
   kubectl logs deployment/keycloak -c theme-downloader
   ```

3. **Check Admin Console**:
   - Themes should appear in dropdown lists
   - If not visible, restart Keycloak pods

### Init Container Issues

Common problems:
- **Network Issues**: Check URL accessibility
- **Permissions**: Ensure proper security context
- **Volume Mounts**: Verify volume configuration

Debug with:
```bash
kubectl describe pod <keycloak-pod>
kubectl logs <keycloak-pod> -c theme-downloader
```

## Production Considerations

### Performance
- Use CDN for theme assets
- Optimize images and CSS
- Enable compression

### Security
- Use HTTPS for theme downloads
- Validate theme integrity
- Regular security updates

### Maintenance
- Version your themes
- Test themes before deployment
- Document customizations

## Example Configurations

### Development Environment
```yaml
keycloak:
  initContainers:
    - name: theme-downloader
      image: curlimages/curl:8.4.0
      args:
        - |
          # Download development themes
          curl -L https://dev-themes.company.com/theme.jar \
            -o /opt/keycloak/providers/theme.jar
```

### Production Environment
```yaml
keycloak:
  initContainers:
    - name: theme-downloader
      image: curlimages/curl:8.4.0
      args:
        - |
          # Download production themes with verification
          curl -L --fail-early https://themes.company.com/theme.jar \
            -o /opt/keycloak/providers/theme.jar
          # Verify checksum
          echo "expected-sha256 /opt/keycloak/providers/theme.jar" | sha256sum -c
```

## Next Steps

1. **Deploy**: Apply the configuration to see NL Design System theme
2. **Host ITlusions Theme**: Upload the JAR and update download URL
3. **Customize**: Modify colors, messages, and layouts as needed
4. **Test**: Verify all login flows work correctly
5. **Document**: Record your theme configuration for team reference

Your Keycloak deployment now supports professional, branded authentication experiences!