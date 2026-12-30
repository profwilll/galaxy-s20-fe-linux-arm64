/* SPDX-License-Identifier: MIT
 * One UTF-8 libvterm screen. No paste, clipboard or OS command handlers.
 */
#include <stdint.h>
#include <string.h>
#include <vterm.h>

static VTerm *vt;
static VTermScreen *screen;
static int cursor_visible, height, width;

static int property(VTermProp prop, VTermValue *value, void *unused)
{
    (void)unused;
    if (prop == VTERM_PROP_CURSORVISIBLE)
        cursor_visible = value->boolean;
    return 1;
}

static const VTermScreenCallbacks callbacks = {.settermprop = property};

void term_close(void)
{
    if (vt)
        vterm_free(vt);
    vt = NULL;
    screen = NULL;
}

int term_size(int rows, int cols)
{
    if (rows <= 0 || cols <= 0 || rows > 160 || cols > 160)
        return -1;
    height = rows;
    width = cols;
    if (vt) {
        vterm_set_size(vt, rows, cols);
        return 0;
    }
    vt = vterm_new(rows, cols);
    if (!vt)
        return -1;
    vterm_set_utf8(vt, 1);
    screen = vterm_obtain_screen(vt);
    if (!screen) {
        term_close();
        return -1;
    }
    cursor_visible = 1;
    vterm_screen_set_callbacks(screen, &callbacks, NULL);
    vterm_screen_enable_altscreen(screen, 1);
    vterm_screen_reset(screen, 1);
    VTermColor fg, bg;
    vterm_color_rgb(&fg, 222, 232, 242);
    vterm_color_rgb(&bg, 8, 14, 22);
    vterm_screen_set_default_colors(screen, &fg, &bg);
    VTermState *state = vterm_obtain_state(vt);
    const uint32_t palette[] = {
        0x141f2b, 0xff8382, 0x69e7ba, 0xffcf78, 0x84b9ff, 0xd4a2ff, 0x75dcf5, 0xdee8f2,
        0x818fa7, 0xff9798, 0x99f8ce, 0xffdf91, 0xa9ccff, 0xe2c5ff, 0x9beeff, 0xffffff,
    };
    for (int i = 0; i < 16; i++) {
        VTermColor color;
        vterm_color_rgb(&color, palette[i] >> 16, palette[i] >> 8, palette[i]);
        vterm_state_set_palette_color(state, i, &color);
    }
    return 0;
}

size_t term_feed(const char *data, size_t len)
{
    if (!vt)
        return 0;
    size_t used = vterm_input_write(vt, data, len);
    vterm_screen_flush_damage(screen);
    return used;
}

void term_key(int key, int codepoint, int control)
{
    if (!vt)
        return;
    VTermModifier mod = control ? VTERM_MOD_CTRL : VTERM_MOD_NONE;
    if (key)
        vterm_keyboard_key(vt, key, mod);
    else
        vterm_keyboard_unichar(vt, codepoint, mod);
}

size_t term_reply(char *bytes, size_t capacity)
{
    return vt ? vterm_output_read(vt, bytes, capacity) : 0;
}

/* A stable, fixed-size representation independent of libvterm's bitfields. */
struct cell {
    uint32_t text[6];
    uint8_t fg[3], bg[3], width, style;
};
_Static_assert(sizeof(struct cell) == 32 && VTERM_MAX_CHARS_PER_CELL == 6, "cell layout");

static void rgb(uint8_t out[3], VTermColor color)
{
    vterm_screen_convert_color_to_rgb(screen, &color);
    out[0] = color.rgb.red;
    out[1] = color.rgb.green;
    out[2] = color.rgb.blue;
}

int term_snapshot(struct cell *out, size_t length)
{
    if (!vt || !out || length != (size_t)height * width * sizeof(*out))
        return -1;
    VTermPos cursor;
    vterm_state_get_cursorpos(vterm_obtain_state(vt), &cursor);
    memset(out, 0, length);
    for (int y = 0; y < height; y++) {
        for (int x = 0; x < width; x++, out++) {
            VTermScreenCell c = {0};
            if (!vterm_screen_get_cell(screen, (VTermPos){y, x}, &c))
                continue;
            if (!c.attrs.conceal && c.chars[0] != UINT32_MAX)
                memcpy(out->text, c.chars, sizeof(out->text));
            rgb(out->fg, c.attrs.reverse ? c.bg : c.fg);
            rgb(out->bg, c.attrs.reverse ? c.fg : c.bg);
            out->width = c.width;
            out->style = (c.attrs.bold ? 1 : 0) | (c.attrs.underline ? 2 : 0);
            if (cursor_visible && x == cursor.col && y == cursor.row)
                out->style |= 4;
        }
    }
    return 0;
}
