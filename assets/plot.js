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
  gd.addEventListener('mousedown', () => { interacting = true; });
  gd.addEventListener(
    'wheel',
    () => {
      interacting = true;
      clearTimeout(wheelTimer);
      wheelTimer = setTimeout(() => { interacting = false; }, 400);
    },
    { passive: true }
  );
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
      .catch(reportError);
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
