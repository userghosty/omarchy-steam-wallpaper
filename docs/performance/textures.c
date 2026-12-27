// Count observed operations in a short isolated Qt run. Do not use for timing.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
#include <EGL/egl.h>
#include <GLES3/gl3.h>
typedef __eglMustCastToProperFunctionPointerType Proc;
static Proc realproc(const char *name) {
  __typeof__(&eglGetProcAddress) get = dlsym(RTLD_NEXT, "eglGetProcAddress");
  if (!get) {
    fprintf(stderr, "Probe needs EGL\n");
    exit(2);
  }
  return get(name);
}
static void allocation(const char *op, GLenum target, int fmt, int width,
                       int height) {
  if (target != GL_TEXTURE_2D || width < 64)
    return;
  GLint id = 0;
  ((__typeof__(&glGetIntegerv))realproc("glGetIntegerv"))(GL_TEXTURE_BINDING_2D,
                                                          &id);
  fprintf(stderr, "PERFTEX %s %p %d %x %dx%d\n", op, eglGetCurrentContext(), id,
          fmt, width, height);
}
void glTexImage2D(GLenum t, GLint level, GLint fmt, GLsizei w, GLsizei h,
                  GLint b, GLenum f, GLenum type, const void *p) {
  if (!level)
    allocation("image", t, fmt, w, h);
  ((__typeof__(&glTexImage2D))realproc("glTexImage2D"))(t, level, fmt, w, h, b,
                                                        f, type, p);
}
void glTexStorage2D(GLenum t, GLsizei n, GLenum f, GLsizei w, GLsizei h) {
  allocation("storage", t, f, w, h);
  ((__typeof__(&glTexStorage2D))realproc("glTexStorage2D"))(t, n, f, w, h);
}
Proc eglGetProcAddress(const char *name) {
  if (!realproc(name))
    return NULL;
  if (!strcmp(name, "glTexImage2D"))
    return (Proc)glTexImage2D;
  if (!strcmp(name, "glTexStorage2D"))
    return (Proc)glTexStorage2D;
  return realproc(name);
}
#include <libavcodec/avcodec.h>
#include <libavutil/hwcontext.h>
#include <libavutil/pixdesc.h>
int avcodec_receive_frame(AVCodecContext *ctx, AVFrame *frame) {
  __typeof__(&avcodec_receive_frame) real =
      dlsym(RTLD_NEXT, "avcodec_receive_frame");
  if (!real) {
    fprintf(stderr, "Probe needs matching libavcodec\n");
    exit(2);
  }
  int ret = real(ctx, frame);
  if (!ret && ctx->codec_type == AVMEDIA_TYPE_VIDEO && frame->hw_frames_ctx) {
    AVHWFramesContext *pool = (void *)frame->hw_frames_ctx->data;
    fprintf(stderr, "PERFDEC %p %p %d %s %dx%d %p\n", (void *)ctx, (void *)pool,
            pool->initial_pool_size, av_get_pix_fmt_name(pool->sw_format),
            pool->width, pool->height, (void *)frame->data[0]);
  }
  return ret;
}
int av_hwframe_transfer_data(AVFrame *dst, const AVFrame *src, int flags) {
  __typeof__(&av_hwframe_transfer_data) real =
      dlsym(RTLD_NEXT, "av_hwframe_transfer_data");
  if (!real) {
    fprintf(stderr, "Probe needs matching libavutil\n");
    exit(2);
  }
  int ret = real(dst, src, flags);
  if (!ret)
    fprintf(stderr, "PERFCOPY %d %d\n", src->format, dst->format);
  return ret;
}
