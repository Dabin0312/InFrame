'use strict';

const here = new URL('./', self.location.href);
let startup;
let latest = 0;

async function initialize() {
  importScripts(new URL('pyodide.js', here).href);
  const py = await loadPyodide({ indexURL: here.href });
  const modules = ['dial-detector.onnx', 'photo_reader.py', 'view_pair.py', 'dial.py', 'native_pigment.py',
    'face_geometry.py', 'rim_pointer.py', 'angular.py', 'web_pose.py', 'dial-landmarks.onnx', '../silver_sector.py'];
  await Promise.all([
    py.loadPackage(['numpy', 'opencv-python']),
    ...modules.map(async path => {
      const url = new URL(path, here);
      if (path.endsWith(".py")) url.search = self.location.search;
      const response = await fetch(url);
      if (!response.ok) throw Error('점검 파일을 불러오지 못했습니다.');
      py.FS.writeFile(path.split('/').pop(), new Uint8Array(await response.arrayBuffer()));
    })
  ]);
  py.runPython('from photo_reader import inspect_rgba, revisit_rgba');
  return {inspect: py.globals.get('inspect_rgba'), revisit: py.globals.get('revisit_rgba')};
}

self.onmessage = async ({data}) => {
  const {id, pixels, width, height} = data;
  latest = id;
  try {
    if (!startup) startup = initialize();
    const {inspect, revisit} = await startup;
    if (id !== latest) return;
    self.postMessage({id, type: 'reading'});
    const result = JSON.parse(inspect(new Uint8Array(pixels), width, height));
    const previous = data.previous;
    let recovered = null;
    if (previous && result.state !== 'unreadable') {
      recovered = JSON.parse(revisit(new Uint8Array(previous.pixels), previous.width, previous.height,
        JSON.stringify(previous.result), new Uint8Array(pixels), width, height, JSON.stringify(result)));
    }
    self.postMessage({id, type: 'result', result, recovered});
  } catch (error) {
    console.error('Photo reader:', error);
    self.postMessage({id, type: 'error'});
  }
};
