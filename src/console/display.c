/* SPDX-License-Identifier: MIT
 * One DSI output and two software scanout buffers on the CVJ1 MSM driver.
 * The caller supplies an open DRM descriptor. All ioctls run after setuid.
 */
#include <drm_fourcc.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <sys/mman.h>
#include <xf86drm.h>
#include <xf86drmMode.h>

enum { WIDTH = 1080, HEIGHT = 2400, ROW = WIDTH * 4 };

struct frame {
    uint32_t id, pitch;
    uint8_t *bytes;
};

struct property {
    uint32_t object, key;
};

static struct {
    int fd, index;
    bool on;
    uint32_t connector, crtc, plane, blob;
    struct frame frames[2];
    struct property output, mode, active, fb, source;
    struct property rect[8];
} panel;

static const char *const geometry[] = {
    "SRC_X", "SRC_Y", "SRC_W", "SRC_H", "CRTC_X", "CRTC_Y", "CRTC_W", "CRTC_H"
};
static const uint32_t sizes[] = {0, 0, WIDTH << 16, HEIGHT << 16, 0, 0, WIDTH, HEIGHT};

static int lookup(uint32_t id, uint32_t type, const char *name,
                  struct property *result, uint64_t *value)
{
    drmModeObjectProperties *all = drmModeObjectGetProperties(panel.fd, id, type);
    if (!all)
        return -1;
    int rc = -1;
    for (uint32_t i = 0; i < all->count_props; i++) {
        drmModePropertyRes *prop = drmModeGetProperty(panel.fd, all->props[i]);
        if (!prop)
            continue;
        if (strcmp(name, prop->name) == 0) {
            if (result)
                *result = (struct property){id, prop->prop_id};
            if (value)
                *value = all->prop_values[i];
            rc = 0;
        }
        drmModeFreeProperty(prop);
        if (!rc)
            break;
    }
    drmModeFreeObjectProperties(all);
    return rc;
}

static int route(drmModeRes *resources)
{
    for (int i = 0; i < resources->count_connectors; i++) {
        drmModeConnector *conn = drmModeGetConnector(panel.fd, resources->connectors[i]);
        if (!conn)
            continue;
        if (conn->connector_type != DRM_MODE_CONNECTOR_DSI ||
            conn->connection != DRM_MODE_CONNECTED || conn->connector_type_id != 1) {
            drmModeFreeConnector(conn);
            continue;
        }
        panel.connector = conn->connector_id;
        for (int j = 0; j < conn->count_modes; j++) {
            drmModeModeInfo *m = &conn->modes[j];
            if (m->hdisplay == WIDTH && m->vdisplay == HEIGHT && m->vrefresh == 60) {
                if (drmModeCreatePropertyBlob(panel.fd, m, sizeof(*m), &panel.blob))
                    panel.blob = 0;
                break;
            }
        }
        int index = -1;
        for (int j = 0; j < conn->count_encoders && index < 0; j++) {
            drmModeEncoder *enc = drmModeGetEncoder(panel.fd, conn->encoders[j]);
            if (!enc)
                continue;
            for (int k = 0; k < resources->count_crtcs && k < 32; k++) {
                if (!(enc->possible_crtcs & (1U << k)))
                    continue;
                if (enc->crtc_id && enc->crtc_id != resources->crtcs[k])
                    continue;
                panel.crtc = resources->crtcs[k];
                index = k;
                break;
            }
            drmModeFreeEncoder(enc);
        }
        drmModeFreeConnector(conn);
        return panel.blob ? index : -1;
    }
    return -1;
}

static int select_plane(int index)
{
    drmModePlaneRes *planes = drmModeGetPlaneResources(panel.fd);
    if (!planes)
        return -1;
    for (uint32_t i = 0; i < planes->count_planes && !panel.plane; i++) {
        drmModePlane *p = drmModeGetPlane(panel.fd, planes->planes[i]);
        if (!p)
            continue;
        uint64_t type = 0;
        if ((p->possible_crtcs & (1U << index)) &&
            (!p->crtc_id || p->crtc_id == panel.crtc) &&
            !lookup(p->plane_id, DRM_MODE_OBJECT_PLANE, "type", NULL, &type) &&
            type == DRM_PLANE_TYPE_PRIMARY) {
            for (uint32_t j = 0; j < p->count_formats; j++)
                if (p->formats[j] == DRM_FORMAT_XRGB8888)
                    panel.plane = p->plane_id;
        }
        drmModeFreePlane(p);
    }
    drmModeFreePlaneResources(planes);
    return panel.plane ? 0 : -1;
}

static int allocate(struct frame *f)
{
    struct drm_mode_create_dumb buf = {.width = WIDTH, .height = HEIGHT, .bpp = 32};
    if (drmIoctl(panel.fd, DRM_IOCTL_MODE_CREATE_DUMB, &buf) ||
        buf.pitch < ROW || buf.size < (uint64_t)buf.pitch * HEIGHT)
        return -1;
    struct drm_mode_map_dumb map = {.handle = buf.handle};
    if (drmIoctl(panel.fd, DRM_IOCTL_MODE_MAP_DUMB, &map))
        return -1;
    f->pitch = buf.pitch;
    f->bytes = mmap(NULL, buf.size, PROT_READ | PROT_WRITE, MAP_SHARED, panel.fd, map.offset);
    if (f->bytes == MAP_FAILED)
        return -1;
    uint32_t handles[4] = {buf.handle}, pitches[4] = {buf.pitch}, offsets[4] = {0};
    return drmModeAddFB2(panel.fd, WIDTH, HEIGHT, DRM_FORMAT_XRGB8888,
                         handles, pitches, offsets, &f->id, 0);
}

int panel_start(int fd)
{
    panel.fd = fd;
    if (!drmIsMaster(fd) || drmSetClientCap(fd, DRM_CLIENT_CAP_ATOMIC, 1))
        return -1;
    drmModeRes *resources = drmModeGetResources(fd);
    if (!resources)
        return -2;
    int index = route(resources);
    drmModeFreeResources(resources);
    if (index < 0 || select_plane(index))
        return -3;
    if (lookup(panel.connector, DRM_MODE_OBJECT_CONNECTOR, "CRTC_ID", &panel.output, NULL) ||
        lookup(panel.crtc, DRM_MODE_OBJECT_CRTC, "MODE_ID", &panel.mode, NULL) ||
        lookup(panel.crtc, DRM_MODE_OBJECT_CRTC, "ACTIVE", &panel.active, NULL) ||
        lookup(panel.plane, DRM_MODE_OBJECT_PLANE, "FB_ID", &panel.fb, NULL) ||
        lookup(panel.plane, DRM_MODE_OBJECT_PLANE, "CRTC_ID", &panel.source, NULL))
        return -4;
    for (int i = 0; i < 8; i++)
        if (lookup(panel.plane, DRM_MODE_OBJECT_PLANE, geometry[i], &panel.rect[i], NULL))
            return -4;
    if (allocate(&panel.frames[0]) || allocate(&panel.frames[1]))
        return -5;
    return 0;
}

static int add(drmModeAtomicReq *req, struct property p, uint32_t value)
{
    return drmModeAtomicAddProperty(req, p.object, p.key, value) < 0;
}

static int commit(uint32_t fb, bool modeset)
{
    drmModeAtomicReq *req = drmModeAtomicAlloc();
    if (!req)
        return -1;
    uint32_t flags = modeset ? DRM_MODE_ATOMIC_ALLOW_MODESET : 0;
    int failed = add(req, panel.fb, fb);
    if (modeset) {
        failed |= add(req, panel.source, fb ? panel.crtc : 0);
        failed |= add(req, panel.output, fb ? panel.crtc : 0);
        failed |= add(req, panel.mode, fb ? panel.blob : 0);
        failed |= add(req, panel.active, !!fb);
        if (fb)
            for (int i = 0; i < 8; i++)
                failed |= add(req, panel.rect[i], sizes[i]);
        if (!failed)
            failed = drmModeAtomicCommit(panel.fd, req, flags | DRM_MODE_ATOMIC_TEST_ONLY, NULL);
    }
    if (!failed)
        failed = drmModeAtomicCommit(panel.fd, req, flags, NULL);
    drmModeAtomicFree(req);
    return failed ? -1 : 0;
}

int panel_show(const uint8_t *image, size_t length)
{
    if (!image || length != (size_t)ROW * HEIGHT)
        return -1;
    /* A command-mode panel may defer DISPLAY_ON until the second frame. */
    int count = panel.on ? 1 : 2;
    for (int frame = 0; frame < count; frame++) {
        panel.index ^= 1;
        struct frame *f = &panel.frames[panel.index];
        for (size_t y = 0; y < HEIGHT; y++)
            memcpy(f->bytes + y * f->pitch, image + y * ROW, ROW);
        if (commit(f->id, !panel.on))
            return -1;
        panel.on = true;
    }
    return 0;
}

int panel_sleep(void)
{
    if (panel.on && commit(0, true))
        return -1;
    panel.on = false;
    return 0;
}
