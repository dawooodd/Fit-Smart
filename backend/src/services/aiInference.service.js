const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const backendRoot = process.cwd();
const defaultModelPath = path.join(backendRoot, 'ai-model', 'model', 'fitsmart_model.keras');
const defaultMappingPath = path.join(backendRoot, 'ai-model', 'model', 'class_mapping.json');
const defaultScriptPath = path.join(backendRoot, 'ai-model', 'inference.py');

const FOREIGN_FILENAME_HINTS = [
  'pizza', 'spaghetti', 'spageti', 'pasta', 'burger', 'hamburger', 'sushi',
  'ramen', 'udon', 'taco', 'burrito', 'nachos', 'lasagna', 'steak', 'croissant',
  'waffle', 'pancake', 'hotdog', 'hot_dog', 'fries', 'paella', 'shawarma', 'kebab',
];

function resolvePath(value, fallback) {
  const raw = value || fallback;
  return path.isAbsolute(raw) ? raw : path.resolve(backendRoot, raw);
}

function resolvePythonBin() {
  if (process.env.PYTHON_BIN) return process.env.PYTHON_BIN;
  const winVenvCandidates = [
    path.resolve(backendRoot, '..', '.venv', 'Scripts', 'python.exe'),
    path.resolve(backendRoot, '..', '..', '.venv', 'Scripts', 'python.exe'),
  ];
  for (const cand of winVenvCandidates) {
    if (fs.existsSync(cand)) return cand;
  }
  return process.platform === 'win32' ? 'python' : 'python3';
}

function isModelReady() {
  const modelPath = resolvePath(process.env.FITSMART_MODEL_PATH, defaultModelPath);
  const mappingPath = resolvePath(process.env.FITSMART_MAPPING_PATH, defaultMappingPath);
  const scriptPath = resolvePath(process.env.FITSMART_INFERENCE_SCRIPT, defaultScriptPath);
  const allowDemo = String(process.env.FITSMART_ALLOW_DEMO_AI || '').toLowerCase() === 'true';
  return fs.existsSync(scriptPath) && fs.existsSync(mappingPath) && (fs.existsSync(modelPath) || allowDemo);
}

function getModelStatus() {
  const modelPath = resolvePath(process.env.FITSMART_MODEL_PATH, defaultModelPath);
  const mappingPath = resolvePath(process.env.FITSMART_MAPPING_PATH, defaultMappingPath);
  const scriptPath = resolvePath(process.env.FITSMART_INFERENCE_SCRIPT, defaultScriptPath);
  const allowDemo = String(process.env.FITSMART_ALLOW_DEMO_AI || '').toLowerCase() === 'true';
  let nIndonesianClasses = null;
  if (fs.existsSync(mappingPath)) {
    try {
      const m = JSON.parse(fs.readFileSync(mappingPath, 'utf8'));
      nIndonesianClasses = m.n_indonesian_classes || m.n_classes || null;
    } catch (_) {}
  }
  return {
    ready: fs.existsSync(scriptPath) && fs.existsSync(mappingPath) && (fs.existsSync(modelPath) || allowDemo),
    mode: fs.existsSync(modelPath) ? 'tensorflow' : allowDemo ? 'demo' : 'missing-model',
    modelPath,
    mappingPath,
    scriptPath,
    pythonBin: resolvePythonBin(),
    hasModel: fs.existsSync(modelPath),
    hasMapping: fs.existsSync(mappingPath),
    hasScript: fs.existsSync(scriptPath),
    nIndonesianClasses,
  };
}

function mapPredictionToAnalysis(result) {
  const top = result.top_predictions || [];
  const best = top[0] || {};
  const isNusantara = result.is_nusantara !== false && best.is_nusantara !== false;
  const nutrition = isNusantara ? (best.nutrition || {}) : {};

  return {
    detectedFoods: top.map((item) => ({
      label: item.label,
      displayName: item.display_name || item.label,
      region: item.region || null,
      isNusantara: item.is_nusantara !== false,
      confidence: item.confidence,
      nutrition: item.nutrition || {},
    })),
    estimatedCalories: isNusantara
      ? (Math.round(Number(nutrition.calories || nutrition.kalori || nutrition.energy_kcal || 0)) || null)
      : null,
    estimatedProtein: isNusantara
      ? (Number(nutrition.protein || nutrition.protein_g || 0) || null)
      : null,
    estimatedCarbs: isNusantara
      ? (Number(nutrition.carbs || nutrition.carbohydrate || nutrition.karbohidrat || 0) || null)
      : null,
    estimatedFat: isNusantara
      ? (Number(nutrition.fat || nutrition.lemak || 0) || null)
      : null,
    confidenceScore: best.confidence !== undefined ? Math.round(Number(best.confidence) * 10000) / 100 : null,
    aiResponse: {
      provider: 'FitSmart TensorFlow model (100 Nusantara + OOD Guard)',
      predictedClass: result.predicted_class,
      displayName: result.display_name || result.predicted_class,
      region: result.region || null,
      isNusantara,
      rejectionReason: result.rejection_reason || null,
      message: result.message || null,
      confidence: result.confidence,
      topPredictions: top,
      raw: result,
    },
    status: 'completed',
  };
}

function runDemoFallback(imagePath, mappingPath) {
  const fname = path.basename(imagePath).toLowerCase();
  if (FOREIGN_FILENAME_HINTS.some((kw) => fname.includes(kw))) {
    return mapPredictionToAnalysis({
      predicted_class: 'Bukan Makanan Khas Nusantara',
      display_name: 'Bukan Makanan Khas Nusantara',
      is_nusantara: false,
      rejection_reason: 'demo_foreign_filename_match',
      confidence: 0.94,
      message: 'Foto terdeteksi bukan makanan khas Nusantara. Silakan unggah foto makanan khas Indonesia.',
      top_predictions: [
        {
          label: 'Bukan Makanan Khas Nusantara',
          display_name: 'Bukan Makanan Khas Nusantara',
          is_nusantara: false,
          confidence: 0.94,
          nutrition: {},
        },
      ],
    });
  }
  const mapping = JSON.parse(fs.readFileSync(mappingPath, 'utf8'));
  const classes = (mapping.indonesian_classes || mapping.class_names || []).filter(
    (c) => c !== (mapping.ood_class || 'bukan_makanan_nusantara'),
  );
  const matched = classes.find((c) => fname.includes(c.toLowerCase().replace(/\s+/g, '_'))) || classes[0] || 'nasi_goreng';
  const nut = (mapping.nutrition && mapping.nutrition[matched]) || {};
  return mapPredictionToAnalysis({
    predicted_class: matched,
    display_name: (mapping.display_names && mapping.display_names[matched]) || matched,
    region: (mapping.regions && mapping.regions[matched]) || 'Nusantara',
    is_nusantara: true,
    confidence: 0.85,
    top_predictions: [
      {
        label: matched,
        display_name: (mapping.display_names && mapping.display_names[matched]) || matched,
        is_nusantara: true,
        confidence: 0.85,
        nutrition: nut,
      },
    ],
  });
}

function predictFood(imagePath) {
  return new Promise((resolve, reject) => {
    const modelPath = resolvePath(process.env.FITSMART_MODEL_PATH, defaultModelPath);
    const mappingPath = resolvePath(process.env.FITSMART_MAPPING_PATH, defaultMappingPath);
    const scriptPath = resolvePath(process.env.FITSMART_INFERENCE_SCRIPT, defaultScriptPath);
    const allowDemo = String(process.env.FITSMART_ALLOW_DEMO_AI || '').toLowerCase() === 'true';

    if (!isModelReady()) {
      const status = getModelStatus();
      return reject(new Error(`AI model belum siap. Status: ${JSON.stringify(status)}`));
    }

    if (!fs.existsSync(modelPath) && allowDemo) {
      return resolve(runDemoFallback(imagePath, mappingPath));
    }

    const pythonBin = resolvePythonBin();
    const child = spawn(
      pythonBin,
      [scriptPath, '--model', modelPath, '--mapping', mappingPath, '--image', imagePath, '--top-k', '3'],
      { cwd: backendRoot, env: process.env },
    );

    let stdout = '';
    let stderr = '';
    child.stdout.on('data', (data) => { stdout += data.toString(); });
    child.stderr.on('data', (data) => { stderr += data.toString(); });

    child.on('error', reject);
    child.on('close', (code) => {
      if (code !== 0) return reject(new Error(stderr || `AI inference failed with exit code ${code}`));
      try {
        resolve(mapPredictionToAnalysis(JSON.parse(stdout)));
      } catch (error) {
        reject(new Error(`Gagal membaca output AI: ${error.message}`));
      }
    });
  });
}

module.exports = { isModelReady, getModelStatus, predictFood };
