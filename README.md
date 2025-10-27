# Notification Popup Widget

A customizable notification popup widget similar to Elfsight's popup templates, featuring multiple trigger options and layouts.

## Features

- **Multiple Trigger Options:**
  - Manual trigger (button click)
  - Scroll trigger (when element comes into view)
  - Time trigger (after specified delay)
  - Exit intent trigger (mouse movement towards top of page)

- **Multiple Layout Options:**
  - Modal layout (centered overlay)
  - Slide-in layout (slides in from right)
  - Pane layout (slides up from bottom)

- **Customizable Content:**
  - Custom titles and messages
  - Configurable action buttons
  - Emoji support
  - Responsive design

## Files

- `notification-popup.html` - Main HTML file with demo and popup templates
- `popup-styles.css` - CSS styles for all popup layouts and animations
- `popup-script.js` - JavaScript for popup functionality and triggers
- `README.md` - This documentation file

## Usage

1. Open `notification-popup.html` in a web browser
2. Test different trigger options using the control buttons
3. Customize the popup content and styling as needed

## Customization

### Adding New Popup Content

To create a new popup, add HTML to the popup templates section:

```html
<div id="myCustomPopup" class="popup-overlay modal-layout">
    <div class="popup-container">
        <div class="popup-header">
            <h3>Your Title</h3>
            <button class="close-btn" onclick="closePopup('myCustomPopup')">&times;</button>
        </div>
        <div class="popup-content">
            <p>Your message here</p>
            <div class="popup-actions">
                <button class="btn btn-primary" onclick="handleAction('yourAction')">Action</button>
            </div>
        </div>
    </div>
</div>
```

### Triggering Popups Programmatically

```javascript
// Show a popup
showPopup('popupId');

// Close a popup
closePopup('popupId');

// Create a custom popup dynamically
createCustomPopup('Title', 'Message', [
    { text: 'OK', type: 'primary', onclick: 'handleAction("ok")' },
    { text: 'Cancel', type: 'secondary', onclick: 'closePopup("customPopup")' }
]);
```

### Styling

Modify `popup-styles.css` to change:
- Colors and fonts
- Animation effects
- Layout positioning
- Button styles

## Browser Support

- Chrome (latest)
- Firefox (latest)
- Safari (latest)
- Edge (latest)

## License

This project is open source and available under the MIT License.

---

