/* MathMap Plotly 画布桥接：Python -> setSpec；JS -> QWebChannel 回调。 */
window.MathMapPlot = (() => {
  const gd = document.getElementById('plot');
  let bridge = null;
  let channelReady = false;
  let current = null;
  let pending = null;
  let defaultLayout = null;
  let revision = 0;
  let interacting = false;

  let wheelTimer = 0;
  let wheelZoom = null;
  let wheelZoomTimer = 0;
  let zoomBusy = false;
  gd.addEventListener('mousedown', () => { interacting = true; });
  gd.addEventListener('wheel', onWheelZoom, { passive: false });
  window.addEventListener('mouseup', () => { interacting = false; });
  window.addEventListener('blur', () => { interacting = false; });

  const MODEBAR_ZH = {
    'Zoom': '缩放',
    'Pan': '平移',
    'Box Select': '框选',
    'Lasso Select': '套索选择',
    'Zoom in': '放大',
    'Zoom out': '缩小',
    'Autoscale': '自动缩放',
    'Reset axes': '重置视图',
    'Reset camera to default': '重置视角',
    'Reset camera to last save': '恢复视角',
    'Orbit rotation': '旋转',
    'Turntable rotation': '转盘旋转',
    'Zoom camera': '缩放视角',
    'Pan camera': '平移视角',
    'Download plot as a png': '导出 PNG'
  };

  function reportError(err) {
    const message = String((err && err.message) || err || '绘图渲染失败');
    if (bridge && bridge.reportError) {
      bridge.reportError(message);
    } else {
      console.error(message);
    }
  }

  function localizeModebar() {
    document.querySelectorAll('.modebar-btn').forEach((btn) => {
      const title = btn.getAttribute('data-title') || btn.getAttribute('title');
      if (title && MODEBAR_ZH[title]) {
        btn.setAttribute('data-title', MODEBAR_ZH[title]);
        btn.setAttribute('title', MODEBAR_ZH[title]);
      }
    });
  }

  function copyLayout(layout) {
    try {
      return JSON.parse(JSON.stringify(layout || {}));
    } catch (err) {
      return Object.assign({}, layout);
    }
  }

  /* uirevision 每次更新都变化：新图不会被旧的缩放窗口截住。
     用户在新图上的缩放、平移在两次更新之间保持不变。 */
  function apply(payload, useDefaults) {
    if (!payload) return;
    current = payload;
    const config = Object.assign(
      { responsive: true, displaylogo: false },
      payload.config || {}
    );
    const base = useDefaults && defaultLayout
      ? defaultLayout
      : copyLayout(payload.layout);
    defaultLayout = copyLayout(base);
    const layout = Object.assign({}, base, { uirevision: 'rev-' + (++revision) });
    Plotly.react(gd, payload.data || [], layout, config)
      .then(() => { setTimeout(localizeModebar, 0); })
      .catch(reportError);
  }

  function setSpec(payload) {
    if (!channelReady) {
      pending = payload;
      return;
    }
    apply(payload);
  }

  function resetView() {
    if (!current) return;
    apply(current, true);
  }

  function toImage(fmt, scale) {
    if (!current) {
      reportError(new Error('没有可导出的图表'));
      return;
    }
    const width = Math.max(640, gd.clientWidth || 800);
    const height = Math.max(420, gd.clientHeight || 600);
    Plotly.toImage(gd, {
      format: fmt,
      width: width,
      height: height,
      scale: scale || 2
    })
      .then((url) => {
        if (bridge && bridge.exportReady) bridge.exportReady(fmt, url);
      })
      .catch(reportError);
  }

  function thumbnail() {
    if (!current) return;
    if (interacting) {
      setTimeout(thumbnail, 800);
      return;
    }
    Plotly.toImage(gd, {
      format: 'png',
      width: 720,
      height: 450,
      scale: 1.5
    })
      .then((url) => {
        if (bridge && bridge.exportReady) bridge.exportReady('thumb', url);
      })
      .catch(() => {
        // 缩略图失败不打扰用户；通知 Python 清掉待处理项
        if (bridge && bridge.exportReady) bridge.exportReady('thumb', '');
      });
  }

  function markInteracting() {
    interacting = true;
    gd.classList.add('zooming');
    clearTimeout(wheelTimer);
    wheelTimer = setTimeout(() => {
      interacting = false;
      gd.classList.remove('zooming');
    }, 400);
  }

  function onWheelZoom(event) {
    if (!current) return;
    const full = gd._fullLayout;
    if (!full) return;
    if (full.scene) {
      // 3D 用 Plotly 自带的滚轮缩放，只标记交互状态
      markInteracting();
      return;
    }
    const xa = full.xaxis;
    const ya = full.yaxis;
    const size = full._size;
    if (!xa || !ya || !size) return;
    event.preventDefault();

    const rect = gd.getBoundingClientRect();
    const px = Math.min(
      Math.max(event.clientX - rect.left - size.l, 0),
      size.w
    );
    const py = Math.min(
      Math.max(event.clientY - rect.top - size.t, 0),
      size.h
    );
    const [x0, x1] = xa.range;
    const [y0, y1] = ya.range;
    const cx = x0 + (px / size.w) * (x1 - x0);
    const cy = y1 - (py / size.h) * (y1 - y0);
    const dy = event.deltaY * (event.deltaMode === 1 ? 16 : 1);
    const step = Math.min(Math.max(Math.exp(dy * 0.0012), 0.7), 1.4);

    if (!wheelZoom) wheelZoom = { cx, cy, factor: 1 };
    wheelZoom.cx = cx;
    wheelZoom.cy = cy;
    wheelZoom.factor *= step;

    markInteracting();

    if (!wheelZoomTimer) {
      wheelZoomTimer = window.requestAnimationFrame(flushWheelZoom);
    }
  }

  function flushWheelZoom() {
    wheelZoomTimer = 0;
    if (!wheelZoom || !current) return;
    if (zoomBusy) {
      wheelZoomTimer = window.requestAnimationFrame(flushWheelZoom);
      return;
    }
    const zoom = wheelZoom;
    wheelZoom = null;
    const full = gd._fullLayout;
    if (!full || !full.xaxis || !full.yaxis) return;
    const factor = Math.min(Math.max(zoom.factor, 0.25), 4);
    const [x0, x1] = full.xaxis.range;
    const [y0, y1] = full.yaxis.range;
    zoomBusy = true;
    Plotly.relayout(gd, {
      'xaxis.range': [
        zoom.cx + (x0 - zoom.cx) * factor,
        zoom.cx + (x1 - zoom.cx) * factor
      ],
      'yaxis.range': [
        zoom.cy + (y0 - zoom.cy) * factor,
        zoom.cy + (y1 - zoom.cy) * factor
      ]
    })
      .catch(reportError)
      .finally(() => {
        zoomBusy = false;
        if (wheelZoom && !wheelZoomTimer) {
          wheelZoomTimer = window.requestAnimationFrame(flushWheelZoom);
        }
      });
  }

  function resize() {
    try {
      Plotly.Plots.resize(gd);
    } catch (err) {
      /* 页面尚未完成初始化时忽略 */
    }
  }

  function connect() {
    if (typeof QWebChannel === 'undefined' || !window.qt || !qt.webChannelTransport) {
      channelReady = true;
      if (pending) {
        const payload = pending;
        pending = null;
        apply(payload);
      }
      return;
    }
    new QWebChannel(qt.webChannelTransport, (channel) => {
      bridge = channel.objects.plotBridge || null;
      channelReady = true;
      if (bridge && bridge.notifyReady) bridge.notifyReady();
      if (pending) {
        const payload = pending;
        pending = null;
        apply(payload);
      }
    });
  }

  window.addEventListener('resize', resize);
  connect();

  return { setSpec, resetView, toImage, thumbnail, resize };
})();
