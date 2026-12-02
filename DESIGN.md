# PetKit Home design direction

This document captures the visual language of the PetKit Home website and guides the planned application UI revamp. The goal is a warm, calm and capable home for pet care: approachable enough for everyday use and precise enough for device management. The website is the visual reference; the application should adapt these principles to a denser, functional interface rather than copy a marketing page.

## Character

- **Human and home-centered:** lead with the pet and the task, using natural imagery and clear language.
- **Calm and spacious:** generous whitespace, clear groupings, few competing accents, and restrained decoration.
- **Practical and transparent:** show real capabilities and device states, identify unknown data, and distinguish illustrations from actual interface or device images.
- **Consistent across contexts:** preserve the same identity in the public website, standalone server and Home Assistant experience while respecting the host theme.

## Color and themes

Home Assistant blue is the shared accent, with a default of **#03A9F4**. Use it for focus, active states and selected highlights. Because bright blue does not provide sufficient contrast for small white text, use a darker blue for text links or filled buttons, and check contrast for each pairing. The website pairs blue accents with deep blue-black text, pale blue surfaces and neutral backgrounds. A starting palette:

| Role | Website default |
| --- | --- |
| Primary accent | `#03A9F4` |
| Accessible darker accent | `#006E9D` |
| Deep surface | `#075C84` |
| Primary text | `#172C3C` |
| Secondary text | `#566E7D` |
| Page surface | `#F8FAFC` |
| Soft accent | `#E1F3FC` |

For the application inside Home Assistant, consume available theme variables such as `--primary-color`, `--primary-text-color`, `--secondary-text-color`, `--primary-background-color`, `--card-background-color`, and `--divider-color`, with usable standalone fallbacks. Avoid hard-coding the website palette over a user’s theme. Standalone must offer legible light and dark modes and respect system preference. Status colors have meanings distinct from the brand accent; always pair color with text or an icon. Maintain WCAG AA contrast, visible focus, and clear disabled and error states in both modes.

## Typography and layout

Use the existing system sans-serif stack for fast, readable text. Website headings are large and editorial, with an occasional Georgia-style italic word for warmth; reserve this treatment for major headings, never data, controls or long passages. The application should prioritize readable labels and values over decorative typography.

Use a centered content width, a consistent spacing scale, subtle borders, modest corner radii and responsive layouts. The website uses generous section spacing and three-column cards that stack on smaller screens. For the application, allow a comfortable information density, preserve touch targets and avoid horizontal overflow. Group actions by intent and reveal advanced settings progressively.

## Components and interaction

- **Navigation:** plain-language labels and a predictable hierarchy. In the application, keep device overview, history, settings and setup distinct.
- **Cards:** clear title, concise supporting text, meaningful state and consistent spacing. A card should express one concept; avoid turning every field into a separate card.
- **Buttons:** one prominent primary action per context; secondary actions are visually quieter. Destructive operations are explicit and use appropriate confirmation only when warranted.
- **Device states:** distinguish unavailable, unknown, offline and actual zero/off values. Do not invent status from absent telemetry. Include recency and source when they help explain a value.
- **Lists and history:** make time, device, outcome and relevant details easy to scan; preserve raw/debug details behind a deliberate disclosure.
- **Accessibility:** semantic headings and controls, keyboard-operable tabs and menus, visible focus, labels independent of placeholders, reduced-motion support and text alternatives for imagery.

## Imagery and identity

Use the existing PetKit Home logo consistently and give it clear space. Photography should feel natural, bright and lived-in, featuring pets and home environments without presenting a generic device as a specific PetKit product. Mark illustrative images where appropriate. Avoid invented metrics and claims about unsupported devices or features.

## Applying this to the UI revamp

Start with information architecture and observed user tasks, then apply these tokens and components to device overview, history, provisioning and settings. Map the palette to Home Assistant theme variables with dark-mode and standalone fallbacks before rolling it across screens. Review representative desktop and mobile layouts, keyboard navigation, contrast, long device names and unknown/offline states. This document describes the intended direction; it does not claim that the existing app UI has already been redesigned.
