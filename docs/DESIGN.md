---
version: alpha
name: BuySatelliteImages
description: A crisp, trust-first satellite imagery marketplace with strong contrast, lime accents, and utility-focused interfaces.
colors:
  primary: "#123D33"
  secondary: "#C9F26A"
  tertiary: "#EEF0E9"
  neutral: "#FFFFFF"
  surface: "#F6F8F4"
  on-surface: "#14231E"
  accent: "#123D33"
  background: "#FFFFFF"
  text: "#14231E"
  error: "#C94A3F"
  primary-70: "#356358"
  primary-60: "#5F857C"
  primary-20: "#DCE7E3"
  secondary-70: "#A8D53A"
  secondary-60: "#C9F26A"
  border: "#D9DFD8"
typography:
  headline-display:
    fontFamily: Manrope
    fontSize: 52px
    fontWeight: 800
    lineHeight: 55.12px
    letterSpacing: -2.34px
  headline-lg:
    fontFamily: Manrope
    fontSize: 34px
    fontWeight: 800
    lineHeight: 41px
    letterSpacing: -0.68px
  headline-md:
    fontFamily: Manrope
    fontSize: 29px
    fontWeight: 800
    lineHeight: 34.8px
    letterSpacing: -0.58px
  headline-sm:
    fontFamily: Manrope
    fontSize: 24px
    fontWeight: 800
    lineHeight: 29px
    letterSpacing: -0.32px
  body-lg:
    fontFamily: DM Sans
    fontSize: 18px
    fontWeight: 400
    lineHeight: 26px
  body-md:
    fontFamily: DM Sans
    fontSize: 16px
    fontWeight: 400
    lineHeight: 22.95px
  body-sm:
    fontFamily: DM Sans
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
  label-lg:
    fontFamily: Manrope
    fontSize: 14px
    fontWeight: 700
    lineHeight: 18px
    letterSpacing: 0.01em
  label-md:
    fontFamily: Manrope
    fontSize: 13.5px
    fontWeight: 700
    lineHeight: 18px
    letterSpacing: 0.01em
  label-sm:
    fontFamily: Manrope
    fontSize: 12px
    fontWeight: 700
    lineHeight: 16px
    letterSpacing: 0.08em
  nav:
    fontFamily: Manrope
    fontSize: 16px
    fontWeight: 600
    lineHeight: 20px
  overline:
    fontFamily: Manrope
    fontSize: 12px
    fontWeight: 800
    lineHeight: 14px
    letterSpacing: 0.14em
rounded:
  none: 0px
  sm: 4px
  md: 8px
  lg: 12px
  xl: 18px
  full: 9999px
spacing:
  xs: 2px
  sm: 10px
  md: 18px
  lg: 30px
  xl: 64px
  gutter: 24px
  section: 80px
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.neutral}"
    typography: "{typography.label-md}"
    rounded: "{rounded.lg}"
    padding: "12px 22px"
    height: "44px"
  button-secondary:
    backgroundColor: "transparent"
    textColor: "{colors.neutral}"
    typography: "{typography.label-md}"
    rounded: "{rounded.lg}"
    padding: "12px 22px"
    height: "44px"
  button-tertiary:
    backgroundColor: "transparent"
    textColor: "{colors.primary}"
    typography: "{typography.label-md}"
    rounded: "{rounded.none}"
    padding: "0px"
  card:
    backgroundColor: "{colors.tertiary}"
    textColor: "{colors.on-surface}"
    rounded: "{rounded.xl}"
    padding: "26px 24px 24px"
  input:
    backgroundColor: "{colors.neutral}"
    textColor: "{colors.on-surface}"
    rounded: "{rounded.md}"
    padding: "12px 14px"
  chip:
    backgroundColor: "{colors.secondary}"
    textColor: "{colors.primary}"
    typography: "{typography.label-sm}"
    rounded: "{rounded.full}"
    padding: "8px 12px"
---

# BuySatelliteImages

## Overview
This interface feels professional, technical, and confidence-building, with a strong utility-first tone suited to procurement and geospatial workflows. The visual system balances premium editorial typography with a practical product UI, so it reads as both polished and highly actionable. Spacing is moderately spacious in the marketing hero, then tightens into a dense, tool-oriented application area below.

## Colors
- **Primary (#123D33):** A deep evergreen-teal used for the main brand anchor, dark buttons, and key utility surfaces. It carries the trust and technical seriousness of the product.
- **Secondary (#C9F26A):** A vivid lime accent used for prominent calls to action, active navigation, and status chips. It injects energy and makes conversion actions immediately visible.
- **Tertiary (#EEF0E9):** A soft warm gray-green surface used for cards and panel backgrounds. It keeps the interface calm while still feeling natural and material.
- **Neutral (#FFFFFF):** Pure white used for the page background, top navigation, and high-clarity surfaces. It preserves openness around the content.
- **On-surface (#14231E):** The primary text color, a near-black green that reads clearly on light backgrounds. It is the default for body content and headings on pale surfaces.
- **Surface (#F6F8F4):** A subtle off-white page and section tone that supports layered interfaces without harsh contrast. Use it where a softer background is needed than pure white.
- **Border (#D9DFD8):** A muted border color for cards, panels, and form fields. It provides structure without making the UI feel boxed in.
- **Accent / Primary-70 / Primary-60:** Supporting darker-to-lighter variants of the brand green for hover states, depth shifts, and overlays. These are best used sparingly to preserve the crisp main palette.
- **Secondary-70 / Secondary-60:** Lime variants that support emphasis and active states while keeping the same upbeat, high-visibility feel.
- **Error (#C94A3F):** A restrained red reserved for destructive actions, validation, or critical alerts so it does not compete with the brand accent.

## Typography
Manrope is the dominant display and UI family, giving the product a modern, geometric, and highly legible voice. DM Sans is used for paragraph copy and supporting text, creating a softer reading rhythm for descriptive content and interface explanations.

Headlines are heavy, compact, and intentionally tight in tracking. `headline-display`, `headline-lg`, and `headline-md` should be used for hero statements and section titles, with strong negative letter-spacing to match the screenshot’s bold landing-page style.

Body text uses DM Sans with a comfortable line height and neutral weight for readability in longer descriptions, form instructions, and product copy. `body-md` should be the default reading style, while `body-sm` handles helper text and secondary metadata.

Labels and navigation lean on Manrope with semibold or bold weights, keeping controls crisp and scannable. Uppercase or near-uppercase treatment is appropriate for overlines and micro-labels such as section tags, where the source uses increased letter spacing for emphasis.

## Layout
The page uses a full-width marketing hero followed by a dense, split-panel product workspace. Containers feel fluid rather than rigid, but content blocks stay aligned to a clear left edge with strong horizontal breathing room.

Use a rhythm based on the provided spacing scale: 2px for micro-adjustments, 10px and 18px for compact UI separation, 30px for section grouping, and 64px for major page breaks. The product area relies on compact gutters and tight internal padding, while the hero uses larger negative space to emphasize the imagery and headline.

Cards and panels should use generous internal padding, especially for request forms and explanatory content. The overall system favors clear segmentation through spacing and borders over ornate framing.

## Elevation & Depth
The system is mostly flat, with depth created through soft shadows, subtle borders, and tonal contrast rather than heavy layering. The hero image and dark gradient field supply most of the visual drama, while cards and controls are kept clean and restrained.

Use the `sm` shadow for cards and smaller floating UI, and reserve stronger elevation only for overlays or high-priority floating elements. The dark product strip and pale card surfaces should be distinguished primarily by color and border, not by dramatic shadow stacks.

## Shapes
The corner language is soft but disciplined. Buttons use an 12px radius feel, cards sit closer to 18px, and chips are fully pill-shaped to signal quick filters or status.

Overall, the system feels rounded enough to be approachable without becoming playful. Avoid sharp, square geometry for primary surfaces unless a component is intentionally minimal, such as a text link or inline utility.

## Components
### Buttons
Primary buttons should use `button-primary`: dark green fill, white text, Manrope bold label, 12px vertical padding, 22px horizontal padding, and a 44px minimum height. These are the main conversion actions and should be visually dominant.

Secondary buttons should use `button-secondary`: transparent fill with a light border and white text when placed on dark backgrounds. They work well for secondary hero actions and should remain balanced with the primary button without competing for attention.

Tertiary buttons should use `button-tertiary` for inline actions, navigation-like triggers, and low-emphasis links. Keep them text-only and minimal.

Buttons should not feel oversized; they should stay compact and task-oriented, with clear hover states that slightly shift tone rather than introducing heavy shadows.

### Cards
Use `card` for request panels, summary modules, and any content block that needs contained structure. The card should feel softly elevated with a pale warm surface, thin border, and 18px rounding.

Card headings should be strong and concise, while supporting text stays lighter and smaller. Internal spacing should be generous at the top and slightly tighter at the bottom, matching the observed panel rhythm.

### Inputs
Inputs should be calm and functional: white or very light fills, subtle borders, and moderate rounding. They should not use heavy shadows or dense chrome.

Field labels should use `label-sm` or `label-md`, and helper text should stay in `body-sm`. Validation states should rely on the `error` color sparingly.

### Chips, badges, and step markers
Use the `chip` treatment for active tags, step numbers, and compact highlighted states. The lime background with dark text creates a strong but friendly emphasis, especially in multi-step request flows.

### Navigation
Top navigation items should use the `nav` style with medium weight and dark text on white. Active items may use the `secondary` color as a pill background to indicate the current page.

Dropdown indicators should stay minimal and understated, matching the product’s functional, uncluttered tone.

### Maps and utility panes
Map controls, mode selectors, and toolbars should remain compact, clearly segmented, and high-contrast. Use borders and tonal shifts to separate control groups, not decorative containers.

## Do's and Don'ts
- Do keep primary actions bold, compact, and clearly separated from secondary actions.
- Do use the lime accent only for genuine emphasis, not as a general-purpose fill everywhere.
- Do maintain strong contrast between dark utility surfaces and light content panels.
- Do prefer Manrope for headings, labels, and controls, and DM Sans for reading copy.
- Don't introduce heavy gradients, glossy effects, or ornate shadows that undermine the clean technical feel.
- Don't use large corner radii on cards or panels; the system should stay controlled and architectural.
- Don't overcrowd the layout with too many competing accents or visual states.
- Don't make body text overly tight or condensed; readability matters in the utility sections.