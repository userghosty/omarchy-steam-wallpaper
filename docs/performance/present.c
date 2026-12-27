#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <wayland-client.h>
#include <wayland-egl.h>
#include <EGL/egl.h>
#include "p.h"
// Diagnostic only: a single EGL window on an isolated test output.
static struct wl_surface *surface;
static struct wl_display *display;
static struct wl_event_queue *queue;
static struct wp_presentation *pres;
static void global(void *data, struct wl_registry *registry, uint32_t name,
                   const char *interface, uint32_t version) {
  if (!strcmp(interface, "wp_presentation"))
    pres = wl_registry_bind(registry, name, &wp_presentation_interface, 1);
}
static void removed(void *data, struct wl_registry *registry, uint32_t name) {}
static const struct wl_registry_listener reg = {global, removed};
static void clock_id(void *data, struct wp_presentation *p, uint32_t id) {}
static const struct wp_presentation_listener listener = {clock_id};
struct wl_egl_window *wl_egl_window_create(struct wl_surface *s, int w, int h) {
  __typeof__(&wl_egl_window_create) real =
      dlsym(RTLD_NEXT, "wl_egl_window_create");
  if (!real || surface) {
    fprintf(stderr, "Probe requires one Wayland EGL window\n");
    exit(2);
  }
  if (!display) {
    display = wl_proxy_get_display((struct wl_proxy *)s);
    queue = wl_display_create_queue(display);
    struct wl_registry *r = wl_display_get_registry(display);
    wl_proxy_set_queue((struct wl_proxy *)r, queue);
    wl_registry_add_listener(r, &reg, NULL);
    wl_display_roundtrip_queue(display, queue);
    if (pres)
      wp_presentation_add_listener(pres, &listener, NULL);
    wl_registry_destroy(r);
  }
  surface = s;
  return real(s, w, h);
}
static void sync_output(void *d, struct wp_presentation_feedback *f,
                        struct wl_output *o) {}
static void presented(void *d, struct wp_presentation_feedback *f, uint32_t hi,
                      uint32_t lo, uint32_t ns, uint32_t ref, uint32_t a,
                      uint32_t b, uint32_t flags) {
  fprintf(stderr, "PERFSTAMP %lu shown %u.%09u\n", (unsigned long)d, lo, ns);
  wp_presentation_feedback_destroy(f);
}
static void discarded(void *d, struct wp_presentation_feedback *f) {
  fprintf(stderr, "PERFSTAMP %lu lost\n", (unsigned long)d);
  wp_presentation_feedback_destroy(f);
}
static const struct wp_presentation_feedback_listener done = {
    sync_output, presented, discarded};
EGLBoolean eglSwapBuffers(EGLDisplay dpy, EGLSurface win) {
  __typeof__(&eglSwapBuffers) real = dlsym(RTLD_NEXT, "eglSwapBuffers");
  if (!real) {
    fprintf(stderr, "Probe requires EGL\n");
    exit(2);
  }
  if (pres && surface) {
    wl_display_dispatch_queue_pending(display, queue);
    struct timespec t;
    clock_gettime(CLOCK_REALTIME, &t);
    struct wp_presentation_feedback *f =
        wp_presentation_feedback(pres, surface);
    wp_presentation_feedback_add_listener(
        f, &done, (void *)(t.tv_sec * 1000000ul + t.tv_nsec / 1000));
  }
  return real(dpy, win);
}
