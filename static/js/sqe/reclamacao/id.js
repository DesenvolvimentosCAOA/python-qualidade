// Minimal navigation logic for ID flow
function getBrandIdPrefix(brandName){
	const normalized = String(brandName || '')
		.trim()
		.toLowerCase()
		.normalize('NFD')
		.replace(/[\u0300-\u036f]/g, '');
	if (normalized === 'chery') return 'CH';
	if (normalized === 'changan') return 'CG';
	if (normalized === 'hyundai') return 'HY';
	if (normalized === 'nacional') return 'NBR';
	return '';
}

window.__lastGeneratedId = window.__lastGeneratedId || { bqr: '', tipo_id: '' };
const completionState = {
	bqr: '',
	tipoId: '',
	recordId: 0,
	folder: '',
	pendingEvidence: false,
	uploadCompleted: false,
};
const idPageConfig = document.getElementById('id-page-config');
const ID_SUBMIT_URL = idPageConfig?.dataset.submitUrl || '/sqe/reclamacoes/id/submit';
const ID_SUBPARTES_SUBMIT_URL = idPageConfig?.dataset.subpartesSubmitUrl || '/sqe/reclamacoes/id/subpartes/submit';
const ID_SUBPARTES_LIST_URL = idPageConfig?.dataset.subpartesListUrl || '/sqe/reclamacoes/id/subpartes/list';
const ID_EVIDENCE_CREATE_URL = idPageConfig?.dataset.evidenceCreateUrl || '/sqe/reclamacoes/id/evidencias/create-folder';
const ID_EVIDENCE_UPLOAD_URL = idPageConfig?.dataset.evidenceUploadUrl || '/sqe/reclamacoes/id/evidencias/upload';
const ID_ENVIADAS_URL = idPageConfig?.dataset.enviadasUrl || '/sqe/reclamacoes/enviadas';
const ID_ENVIADAS_DETAIL_URL_TEMPLATE = idPageConfig?.dataset.enviadasDetailUrlTemplate || '/sqe/reclamacoes/enviadas/__SOURCE__/__RID__/detail';
const ID_DETECTION_ANALYZE_URL = idPageConfig?.dataset.detectionAnalyzeUrl || '';
const ID_PROCESS_CATALOG_URL = idPageConfig?.dataset.processCatalogUrl || '/banco-dados/api/job-process-availability';

(function(){
	const screens = ['screen-start','screen-marca','screen-carro','screen-versao','screen-peca','screen-subpeca','screen-form'];
	const screenIndex = Object.fromEntries(screens.map((s, idx) => [s, idx]));
	const stack = [];
	let suppressReviewPendingNotice = false;
	let suppressEvidencePendingNotice = false;
	let flowType = null; // 'peca_inteira' | 'melhoria' | 'sub_parte'
	const CAR_BY_BRAND = {
		chery: ['Tiggo 5','Tiggo 7','Tiggo 8'],
		changan: ['S202','C928','C655'],
		hyundai: ['HR','New Tucson']
	};
	// Car image filenames under /static/img/cars
	const CAR_IMAGE_MAP = {
		'Tiggo 5': 'tiggo5.png',
		'Tiggo 7': 'tiggo7.png',
		'Tiggo 8': 'tiggo8.png',
		'HR': 'HR.png',
		'New Tucson': 'tucson.png',
		'S202': 'S202.png',
		'C928': 'C928.png',
		'C655': 'C655.png'
	};
	function getCarImageSrc(name){
		const f = CAR_IMAGE_MAP[name];
		return f ? `/static/img/cars/${f}` : null;
	}
	const VERSIONS_BY_CAR = {
		// Chery
		'Tiggo 5': ['T19 ICE HC','T19 ICE LC','T19 48V ADAS','T19 FL2'],
		'Tiggo 7': ['T1E ICE LC','T1E ADAS','T1E 48V ADAS'],
		'Tiggo 8': ['T18 FL3'],
		// Hyundai
		'HR': ['DBLE','D984'],
		'New Tucson': ['FL PE'],
		// Changan
		'S202': ['S202 Comum','S202 LV2','S202 LV4'],
		'C928': ['C928 Comum','C928 LV2','C928 LV4'],
		'C655': ['C655 Comum','C655 LV2','C655 LV4']
	};
	const JOB_TABLE_BY_SELECTION = new Map();
	const CAR_STATUS_BY_NAME = new Map();
	const VERSION_STATUS_BY_SELECTION = new Map();
	const PROCESS_DISABLED_BRANDS = new Set();
	let selectedJobTable = '';

	function jobSelectionKey(brand, car, version){
		return [brand, car, version].map(value => String(value || '').trim().toLowerCase()).join('|');
	}

	async function loadProcessAvailability(){
		try {
			const response = await fetch(ID_PROCESS_CATALOG_URL, {headers: {'Accept': 'application/json'}});
			const result = await response.json();
			if (!response.ok || !result.ok) throw new Error(result.error || 'Catálogo indisponível.');
			const enabledBrands = new Set();
			(result.brands || []).forEach((brand) => {
				const brandKey = String(brand.key || '').toLowerCase();
				const enabledCars = (brand.cars || []).filter((car) => car.enabled && (car.versions || []).some((version) => version.enabled));
				CAR_BY_BRAND[brandKey] = enabledCars.map((car) => car.label);
				enabledCars.forEach((car) => {
					CAR_STATUS_BY_NAME.set(jobSelectionKey(brandKey, car.label, ''), car.status);
					const enabledVersions = (car.versions || []).filter((version) => version.enabled);
					VERSIONS_BY_CAR[car.label] = enabledVersions.map((version) => version.versao);
					enabledVersions.forEach((version) => JOB_TABLE_BY_SELECTION.set(
						jobSelectionKey(brandKey, car.label, version.versao),
						version.table_name,
					));
					enabledVersions.forEach((version) => VERSION_STATUS_BY_SELECTION.set(
						jobSelectionKey(brandKey, car.label, version.versao),
						version.status,
					));
				});
				if (brand.enabled && brand.status !== 'obsoleto' && enabledCars.length) enabledBrands.add(brandKey);
			});
			PROCESS_DISABLED_BRANDS.clear();
			['chery', 'changan', 'hyundai'].forEach((key) => { if (!enabledBrands.has(key)) PROCESS_DISABLED_BRANDS.add(key); });
			Object.entries({'marca-chery':'chery', 'marca-changan':'changan', 'marca-hyundai':'hyundai'}).forEach(([id, key]) => {
				document.getElementById(id)?.classList.toggle('hidden', !enabledBrands.has(key));
			});
		} catch (error) {
			console.warn('Não foi possível aplicar a disponibilidade dos jobs.', error);
		}
	}

	function getSelectedModelLabel(){
		const carName = String(selectedCar || '').trim();
		const versionName = String(selectedVersion || '').trim();
		if (!versionName) return carName;
		if (selectedBrand !== 'changan') return versionName;
		if (!carName) return versionName;
		const upperCar = carName.toUpperCase();
		const upperVersion = versionName.toUpperCase();
		if (upperVersion.startsWith(`${upperCar} `)) return versionName;
		return `${carName} ${versionName}`.trim();
	}

	function getBrandIdPrefix(brandName){
		const normalized = String(brandName || '')
			.trim()
			.toLowerCase()
			.normalize('NFD')
			.replace(/[\u0300-\u036f]/g, '');
		if (normalized === 'chery') return 'CH';
		if (normalized === 'changan') return 'CG';
		if (normalized === 'hyundai') return 'HY';
		if (normalized === 'nacional') return 'NBR';
		return '';
	}

	// Map UI selections to JOB table names
	function getJobTableName(){
		if (!selectedBrand) return null;
		const controlledTable = selectedJobTable || JOB_TABLE_BY_SELECTION.get(jobSelectionKey(selectedBrand, selectedCar, selectedVersion));
		if (controlledTable) return controlledTable;
		const brand = selectedBrand;
		const toKey = (s) => String(s||'').toLowerCase().replace(/\s+/g,'_').replace(/\-+/g,'_').replace(/[()]/g,'').replace(/__+/g,'_');
		if (brand === 'chery'){
			const modelMap = { 'tiggo_5':'tiggo5', 'tiggo_7':'tiggo7', 'tiggo_8':'tiggo8' };
			const verMap = {
				't19_ice_hc':'T19_ICE_HC', 't19_ice_lc':'T19_ICE_LC', 't19_48v_adas':'T19_48V_ADAS',
				't19_fl2':'T19_FL2',
				't1e_ice_lc':'T1E_ICE_LC', 't1e_adas':'T1E_ADAS', 't1e_48v_adas':'T1E_48V_ADAS',
				't18_fl3':'T18_FL3'
			};
			const mk = modelMap[toKey(selectedCar)];
			const vk = verMap[toKey(selectedVersion)];
			if (!mk || !vk) return null;
			return `job_chery_${mk}_${vk}`;
		}
		if (brand === 'hyundai'){
			const modelMap = { 'hr':'hr', 'new_tucson':'tucson' };
			const verMap = { 'dble':'HR_DBLE', 'd984':'HR_D984', 'fl_pe':'TL_FLPE' };
			const mk = modelMap[toKey(selectedCar)];
			const vk = verMap[toKey(selectedVersion)];
			if (!mk || !vk) return null;
			return `job_hyundai_${mk}_${vk}`;
		}
		if (brand === 'changan'){
			const modelMap = { 's202':'s202', 'c928':'c928', 'c655':'c655' };
			const verMap = {
				'comum':'comum', 'lv2':'lv2', 'lv4':'lv4',
				's202_comum':'comum', 's202_lv2':'lv2', 's202_lv4':'lv4',
				'c928_comum':'comum', 'c928_lv2':'lv2', 'c928_lv4':'lv4',
				'c655_comum':'comum', 'c655_lv2':'lv2', 'c655_lv4':'lv4'
			};
			const mk = modelMap[toKey(selectedCar)];
			const vk = verMap[toKey(selectedVersion)];
			if (!mk || !vk) return null;
			return `job_changan_${mk}_${vk}`;
		}
		return null;
	}

	function show(id){
		screens.forEach(s=>{
			const el = document.getElementById(s);
			if (!el) return;
			if (s === id){ el.classList.remove('hidden'); }
			else { el.classList.add('hidden'); }
		});
		updateFlowSummary();
		updateStepProgress(id);
	}

	function closeReviewModal(){
		const modal = document.getElementById('review-modal');
		if (!modal) return;
		try {
			if (typeof modal.close === 'function' && modal.open) {
				modal.close();
			}
		} catch(_) {}
		modal.classList.remove('modal-open');
	}

	function getCompletionFeedbackElements(){
		return {
			wrap: document.getElementById('id-finish-feedback'),
			card: document.getElementById('id-finish-feedback-card'),
			icon: document.getElementById('id-finish-feedback-icon'),
			title: document.getElementById('id-finish-feedback-title'),
			message: document.getElementById('id-finish-feedback-message'),
			detail: document.getElementById('id-finish-feedback-detail'),
			action: document.getElementById('id-finish-feedback-action'),
			dismiss: document.getElementById('id-finish-feedback-dismiss'),
		};
	}

	function hideCompletionFeedback(){
		const { wrap } = getCompletionFeedbackElements();
		if (wrap) wrap.classList.add('hidden');
	}

	function showCompletionFeedback(options = {}){
		const { wrap, card, icon, title, message, detail, action } = getCompletionFeedbackElements();
		if (!wrap || !card || !title || !message || !detail || !action) return;
		const tone = options.tone || 'warning';
		wrap.classList.remove('hidden');
		card.className = `card rid-feedback shadow-sm ${tone === 'success' ? 'border border-success/40 bg-success/10' : 'border border-warning/40 bg-warning/10'}`;
		icon.textContent = '';
		icon.className = `bi rid-feedback-icon ${tone === 'success' ? 'bi-check-circle-fill text-success' : 'bi-exclamation-triangle-fill text-warning'}`;
		title.textContent = options.title || '';
		message.textContent = options.message || '';
		detail.textContent = options.detail || '';
		action.textContent = options.actionLabel || 'Criar pasta e subir evidências';
		action.dataset.action = options.action || '';
		action.classList.toggle('hidden', !options.action);
		window.requestAnimationFrame(() => {
			wrap.scrollIntoView({ block: 'start', behavior: 'smooth' });
		});
	}

	function hasPendingEvidence(){
		return !!(completionState.pendingEvidence && completionState.bqr);
	}

	function buildSentRecordDetailUrl(source, recordId){
		return ID_ENVIADAS_DETAIL_URL_TEMPLATE
			.replace('__SOURCE__', encodeURIComponent(String(source || 'atual')))
			.replace('__RID__', encodeURIComponent(String(recordId || '0')));
	}

	async function syncCompletionEvidenceState(){
		if (!hasPendingEvidence()) return false;
		const recordId = Number(completionState.recordId || window.__lastGeneratedId?.record_id || 0);
		if (!recordId) return true;
		try {
			const response = await fetch(buildSentRecordDetailUrl('atual', recordId), {
				headers: { Accept: 'application/json' },
			});
			if (!response.ok) return true;
			const payload = await response.json();
			if (!payload || !payload.ok) return true;
			const evidenceTotal = Number(payload.evidence?.total || 0);
			const pendenciaStatus = String(payload.pendencia?.status || '').trim().toUpperCase();
			if (evidenceTotal > 0 && pendenciaStatus !== 'ABERTA') {
				completionState.pendingEvidence = false;
				completionState.uploadCompleted = true;
				hideCompletionFeedback();
				return false;
			}
		} catch (_) {
			return true;
		}
		return hasPendingEvidence();
	}

	function refreshCompletionFeedbackState(){
		if (!hasPendingEvidence()) return;
		syncCompletionEvidenceState();
	}

	function goToStartScreen(){
		selectedBrand = null;
		selectedCar = null;
		selectedVersion = null;
		selectedJobTable = '';
		selectedPeca = null;
		selectedSubPeca = null;
		window.__selectedSubPeca = null;
		flowType = null;
		updateBrandOptionsByFlow();
		stack.length = 0;
		show('screen-start');
		stack.push('screen-start');
	}

	function isSubparteFlow(){
		return flowType === 'sub_parte';
	}

	function updateBrandOptionsByFlow(){
		const hyundaiBtn = document.getElementById('marca-hyundai');
		if (!hyundaiBtn) return;
		const hideHyundai = isSubparteFlow() || PROCESS_DISABLED_BRANDS.has('hyundai');
		hyundaiBtn.classList.toggle('hidden', hideHyundai);
	}

	function openPreparedEvidenceFlow(folderPath, bqr){
		hideCompletionFeedback();
		const reviewModal = document.getElementById('review-modal');
		let modalOpened = false;
		const openModal = () => {
			if (modalOpened) return;
			modalOpened = true;
			window.requestAnimationFrame(() => openEvidenceModal(folderPath, bqr));
		};

		if (reviewModal && reviewModal.open) {
			suppressReviewPendingNotice = true;
			reviewModal.addEventListener('close', openModal, { once: true });
			closeReviewModal();
			window.setTimeout(openModal, 150);
			return;
		}

		openModal();
	}

	async function showPendingEvidenceFeedback(){
		if (!hasPendingEvidence()) return;
		const shouldShow = await syncCompletionEvidenceState();
		if (!shouldShow) return;
		const actionLabel = 'Abrir em Reclamações Enviadas';
		showCompletionFeedback({
			tone: 'warning',
			title: 'ID salvo, mas as evidências ainda não foram enviadas',
			message: 'Você saiu sem subir as evidências. Abra este ID em Reclamações Enviadas para criar a pasta e enviar os arquivos dentro do próprio registro.',
			detail: completionState.bqr ? `ID gerado: ${completionState.bqr}` : '',
			action: 'open-sent-record',
			actionLabel,
		});
	}

	function navigateToSentRecord(){
		const recordId = Number(completionState.recordId || window.__lastGeneratedId?.record_id || 0);
		if (!recordId) {
			notify('warning', 'Não foi possível localizar o registro salvo em Reclamações Enviadas.');
			return;
		}
		const url = new URL(ID_ENVIADAS_URL, window.location.origin);
		url.searchParams.set('open_source', 'atual');
		url.searchParams.set('open_id', String(recordId));
		url.searchParams.set('open_tab', 'evidence');
		window.location.href = url.toString();
	}

	function showSuccessfulCompletionFeedback(bqr, uploadCount, compressedImagesCount, compressedVideosCount){
		const parts = [];
		if (bqr) parts.push(`ID: ${bqr}`);
		if (Number(uploadCount || 0) > 0) parts.push(`${uploadCount} arquivo(s) enviado(s)`);
		if (Number(compressedImagesCount || 0) > 0) parts.push(`${compressedImagesCount} imagem(ns) reduzida(s)`);
		if (Number(compressedVideosCount || 0) > 0) parts.push(`${compressedVideosCount} video(s) compactado(s)`);
		showCompletionFeedback({
			tone: 'success',
			title: 'ID finalizado com sucesso',
			message: 'Tudo correu certo. O ID foi salvo, a pasta de evidências foi preparada e os arquivos foram enviados com sucesso.',
			detail: parts.join(' • '),
		});
	}

	const EVIDENCE_INPUT_CONFIG = [
		{ inputId: 'ev-lote', fieldName: 'lote_files', zoneId: 'ev-zone-lote', countId: 'ev-count-lote', previewId: 'ev-preview-lote', clearId: 'ev-clear-lote' },
		{ inputId: 'ev-etiquetas', fieldName: 'etiquetas_files', zoneId: 'ev-zone-etiquetas', countId: 'ev-count-etiquetas', previewId: 'ev-preview-etiquetas', clearId: 'ev-clear-etiquetas' },
		{ inputId: 'ev-pecaok', fieldName: 'pecaok_files', zoneId: 'ev-zone-pecaok', countId: 'ev-count-pecaok', previewId: 'ev-preview-pecaok', clearId: 'ev-clear-pecaok' },
		{ inputId: 'ev-pecang', fieldName: 'pecang_files', zoneId: 'ev-zone-pecang', countId: 'ev-count-pecang', previewId: 'ev-preview-pecang', clearId: 'ev-clear-pecang' },
		{ inputId: 'ev-evidencias', fieldName: 'evidencias_files', zoneId: 'ev-zone-evidencias', countId: 'ev-count-evidencias', previewId: 'ev-preview-evidencias', clearId: 'ev-clear-evidencias' }
	];
	const SUBPARTE_EVIDENCE_FIELDS = new Set(['lote_files', 'pecaok_files', 'pecang_files', 'evidencias_files']);
	const evidenceFilesState = Object.create(null);
	const evidencePreviewUrls = Object.create(null);
		function isSubparteEvidenceTipo(tipo){
			return /SUB/i.test(String(tipo || '').trim());
		}

		function getCurrentEvidenceTipo(){
			return String(completionState.tipoId || window.__lastGeneratedId?.tipo_id || '').trim();
		}

		function getActiveEvidenceConfig(){
			const isSubparte = isSubparteEvidenceTipo(getCurrentEvidenceTipo());
			if (!isSubparte) return EVIDENCE_INPUT_CONFIG;
			return EVIDENCE_INPUT_CONFIG.filter((config) => SUBPARTE_EVIDENCE_FIELDS.has(config.fieldName));
		}

		function applyEvidenceModalProfile(){
			const isSubparte = isSubparteEvidenceTipo(getCurrentEvidenceTipo());
			const grid = document.getElementById('evidence-grid');
			const etiquetaZone = document.getElementById('ev-zone-etiquetas');
			const evidenciasLabel = document.getElementById('ev-label-evidencias');
			if (etiquetaZone) {
				etiquetaZone.classList.toggle('hidden', isSubparte);
			}
			if (grid) {
				grid.classList.toggle('xl:grid-cols-5', !isSubparte);
				grid.classList.toggle('xl:grid-cols-4', isSubparte);
			}
			if (evidenciasLabel) {
				evidenciasLabel.textContent = isSubparte ? 'Foto Subparte' : 'Evidências';
			}
			if (isSubparte) {
				clearEvidenceField('ev-etiquetas');
			}
		}

	const EVIDENCE_IMAGE_COMPRESSION = {
		maxDimension: 2200,
		jpegQuality: 0.78,
		minBytesForCompression: 350 * 1024
	};
	const EVIDENCE_VIDEO_COMPRESSION = {
		maxDimension: 1280,
		videoBitsPerSecond: 1_200_000,
		audioBitsPerSecond: 96_000,
		minBytesForCompression: 2 * 1024 * 1024,
		maxDurationSeconds: 180,
		frameRate: 24
	};

	function isDesktopDropEnabled(){
		try {
			return !!(window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches);
		} catch (_) {
			return false;
		}
	}

	function isAcceptedEvidenceFile(file){
		return !!(file && /^(image|video)\//i.test(String(file.type || '')));
	}

	function canCompressEvidenceImage(file){
		const type = String(file?.type || '').toLowerCase();
		return [
			'image/jpeg',
			'image/jpg',
			'image/png',
			'image/webp'
		].includes(type);
	}

	function canCompressEvidenceVideo(file){
		const type = String(file?.type || '').toLowerCase();
		return /^video\//i.test(type) &&
			typeof MediaRecorder !== 'undefined' &&
			typeof document?.createElement === 'function' &&
			typeof document.createElement('canvas')?.captureStream === 'function';
	}

	function getVideoCompressionMimeType(){
		if (typeof MediaRecorder === 'undefined' || typeof MediaRecorder.isTypeSupported !== 'function') return '';
		const candidates = [
			'video/webm;codecs=vp9,opus',
			'video/webm;codecs=vp8,opus',
			'video/webm'
		];
		for (const mimeType of candidates) {
			if (MediaRecorder.isTypeSupported(mimeType)) return mimeType;
		}
		return '';
	}

	function updateEvidenceUploadProgress(percent, label){
		const wrap = document.getElementById('evidence-upload-status');
		const bar = document.getElementById('evidence-progress-bar');
		const text = document.getElementById('evidence-progress-label');
		const value = document.getElementById('evidence-progress-percent');
		const safePercent = Math.max(0, Math.min(100, Number(percent || 0)));
		if (wrap) wrap.classList.remove('hidden');
		if (bar) bar.value = safePercent;
		if (text && label) text.textContent = label;
		if (value) value.textContent = `${Math.round(safePercent)}%`;
	}

	function hideEvidenceUploadProgress(){
		const wrap = document.getElementById('evidence-upload-status');
		const bar = document.getElementById('evidence-progress-bar');
		const text = document.getElementById('evidence-progress-label');
		const value = document.getElementById('evidence-progress-percent');
		if (wrap) wrap.classList.add('hidden');
		if (bar) bar.value = 0;
		if (text) text.textContent = 'Preparando envio...';
		if (value) value.textContent = '0%';
	}

	function loadImageElement(file){
		return new Promise((resolve, reject) => {
			const fileReader = new FileReader();
			fileReader.onerror = () => reject(new Error('Falha ao ler imagem para compressão.'));
			fileReader.onload = () => {
				const img = new Image();
				img.onload = () => resolve(img);
				img.onerror = () => reject(new Error('Falha ao carregar imagem para compressão.'));
				img.src = fileReader.result;
			};
			fileReader.readAsDataURL(file);
		});
	}

	function canvasToBlob(canvas, mimeType, quality){
		return new Promise((resolve, reject) => {
			canvas.toBlob((blob) => {
				if (blob) resolve(blob);
				else reject(new Error('Falha ao converter imagem comprimida.'));
			}, mimeType, quality);
		});
	}

	function renameFileExtension(fileName, nextExtension){
		const baseName = String(fileName || 'arquivo').replace(/\.[^.]+$/, '');
		return `${baseName}${nextExtension}`;
	}

	function waitForMediaEvent(target, eventName){
		return new Promise((resolve, reject) => {
			const onEvent = () => {
				cleanup();
				resolve();
			};
			const onError = () => {
				cleanup();
				reject(new Error('Falha ao processar video para compactacao.'));
			};
			const cleanup = () => {
				target.removeEventListener(eventName, onEvent);
				target.removeEventListener('error', onError);
			};
			target.addEventListener(eventName, onEvent, { once: true });
			target.addEventListener('error', onError, { once: true });
		});
	}

	async function compressEvidenceImage(file){
		if (!file || !canCompressEvidenceImage(file) || file.size < EVIDENCE_IMAGE_COMPRESSION.minBytesForCompression) {
			return file;
		}

		try {
			const image = await loadImageElement(file);
			const maxDimension = EVIDENCE_IMAGE_COMPRESSION.maxDimension;
			const scale = Math.min(1, maxDimension / Math.max(image.naturalWidth || 1, image.naturalHeight || 1));
			const width = Math.max(1, Math.round((image.naturalWidth || 1) * scale));
			const height = Math.max(1, Math.round((image.naturalHeight || 1) * scale));

			const canvas = document.createElement('canvas');
			canvas.width = width;
			canvas.height = height;
			const context = canvas.getContext('2d', { alpha: true });
			if (!context) return file;
			context.drawImage(image, 0, 0, width, height);

			let targetMimeType = 'image/jpeg';
			let targetQuality = EVIDENCE_IMAGE_COMPRESSION.jpegQuality;
			let targetName = renameFileExtension(file.name, '.jpg');

			if (String(file.type).toLowerCase() === 'image/png' || String(file.type).toLowerCase() === 'image/webp') {
				targetMimeType = 'image/jpeg';
				targetQuality = 0.8;
				targetName = renameFileExtension(file.name, '.jpg');
			}

			const blob = await canvasToBlob(canvas, targetMimeType, targetQuality);
			if (!blob || blob.size >= file.size * 0.95) {
				return file;
			}

			return new File([blob], targetName, {
				type: targetMimeType,
				lastModified: Date.now()
			});
		} catch (_) {
			return file;
		}
	}

	async function compressEvidenceVideo(file){
		if (!file || !canCompressEvidenceVideo(file) || file.size < EVIDENCE_VIDEO_COMPRESSION.minBytesForCompression) {
			return file;
		}

		const mimeType = getVideoCompressionMimeType();
		if (!mimeType) return file;

		let sourceUrl = '';
		let rafId = 0;
		let stream = null;
		let video = null;

		try {
			video = document.createElement('video');
			video.preload = 'metadata';
			video.muted = true;
			video.playsInline = true;

			sourceUrl = URL.createObjectURL(file);
			video.src = sourceUrl;
			await waitForMediaEvent(video, 'loadedmetadata');

			const duration = Number(video.duration || 0);
			if (!Number.isFinite(duration) || duration <= 0 || duration > EVIDENCE_VIDEO_COMPRESSION.maxDurationSeconds) {
				return file;
			}

			const sourceWidth = Math.max(1, Math.round(video.videoWidth || 1));
			const sourceHeight = Math.max(1, Math.round(video.videoHeight || 1));
			const scale = Math.min(1, EVIDENCE_VIDEO_COMPRESSION.maxDimension / Math.max(sourceWidth, sourceHeight));
			const width = Math.max(2, Math.round(sourceWidth * scale));
			const height = Math.max(2, Math.round(sourceHeight * scale));

			const canvas = document.createElement('canvas');
			canvas.width = width;
			canvas.height = height;
			const context = canvas.getContext('2d', { alpha: false });
			if (!context) return file;

			stream = canvas.captureStream(EVIDENCE_VIDEO_COMPRESSION.frameRate);
			try {
				const sourceStream = typeof video.captureStream === 'function'
					? video.captureStream()
					: (typeof video.mozCaptureStream === 'function' ? video.mozCaptureStream() : null);
				(sourceStream?.getAudioTracks?.() || []).forEach((track) => stream.addTrack(track));
			} catch (_) {}

			const chunks = [];
			const recorder = new MediaRecorder(stream, {
				mimeType,
				videoBitsPerSecond: EVIDENCE_VIDEO_COMPRESSION.videoBitsPerSecond,
				audioBitsPerSecond: EVIDENCE_VIDEO_COMPRESSION.audioBitsPerSecond
			});

			const recordedBlobPromise = new Promise((resolve, reject) => {
				recorder.addEventListener('dataavailable', (event) => {
					if (event.data && event.data.size > 0) {
						chunks.push(event.data);
					}
				});
				recorder.addEventListener('error', () => reject(new Error('Falha ao gravar video compactado.')));
				recorder.addEventListener('stop', () => {
					resolve(new Blob(chunks, { type: mimeType.split(';')[0] || 'video/webm' }));
				});
			});

			const drawFrame = () => {
				if (!video || video.paused || video.ended) return;
				context.drawImage(video, 0, 0, width, height);
				rafId = requestAnimationFrame(drawFrame);
			};

			recorder.start(250);
			await video.play();
			drawFrame();
			await waitForMediaEvent(video, 'ended');
			if (rafId) cancelAnimationFrame(rafId);
			if (recorder.state !== 'inactive') recorder.stop();

			const blob = await recordedBlobPromise;
			if (!blob || blob.size <= 0 || blob.size >= file.size * 0.95) {
				return file;
			}

			const targetMimeType = blob.type || mimeType.split(';')[0] || 'video/webm';
			const nextExt = targetMimeType.includes('mp4') ? '.mp4' : '.webm';
			return new File([blob], renameFileExtension(file.name, nextExt), {
				type: targetMimeType,
				lastModified: Date.now()
			});
		} catch (_) {
			return file;
		} finally {
			if (rafId) cancelAnimationFrame(rafId);
			if (video) {
				try { video.pause(); } catch (_) {}
				try { video.removeAttribute('src'); video.load(); } catch (_) {}
			}
			if (stream) {
				(stream.getTracks?.() || []).forEach((track) => {
					try { track.stop(); } catch (_) {}
				});
			}
			if (sourceUrl) {
				try { URL.revokeObjectURL(sourceUrl); } catch (_) {}
			}
		}
	}

	async function buildCompressedEvidencePayload(){
		const compressedByField = Object.create(null);
		const queue = getActiveEvidenceConfig().flatMap((config) => {
			return getEvidenceFiles(config.inputId).map((file) => ({ config, file }));
		});
		const total = queue.length;
		let processed = 0;
		let compressedImagesCount = 0;
		let compressedVideosCount = 0;

		for (const item of queue) {
			updateEvidenceUploadProgress(total ? (processed / total) * 35 : 0, `Preparando arquivos (${processed}/${total})`);
			const isVideo = /^video\//i.test(String(item.file?.type || ''));
			let preparedFile = item.file;
			if (isVideo) {
				// Vídeos são processados no backend para manter áudio e padronizar MP4.
				preparedFile = item.file;
			} else {
				preparedFile = await compressEvidenceImage(item.file);
				if (preparedFile !== item.file) compressedImagesCount += 1;
			}
			compressedByField[item.config.fieldName] = compressedByField[item.config.fieldName] || [];
			compressedByField[item.config.fieldName].push(preparedFile);
			processed += 1;
		}

		const compressedCount = compressedImagesCount + compressedVideosCount;
		const details = [];
		if (compressedImagesCount) details.push(`${compressedImagesCount} imagem(ns)`);
		if (compressedVideosCount) details.push(`${compressedVideosCount} video(s)`);
		updateEvidenceUploadProgress(total ? 35 : 0, `Preparação concluída${compressedCount ? `, ${details.join(' e ')} reduzido(s)` : ''}.`);
		return { compressedByField, total, compressedCount, compressedImagesCount, compressedVideosCount };
	}

	function uploadEvidenceFormData(formData){
		return new Promise((resolve, reject) => {
			const xhr = new XMLHttpRequest();
			xhr.open('POST', ID_EVIDENCE_UPLOAD_URL, true);
			xhr.responseType = 'json';

			xhr.upload.addEventListener('progress', (event) => {
				if (!event.lengthComputable) {
					updateEvidenceUploadProgress(60, 'Enviando arquivos...');
					return;
				}
				const uploadPercent = 35 + ((event.loaded / event.total) * 65);
				updateEvidenceUploadProgress(uploadPercent, 'Enviando arquivos...');
			});

			xhr.addEventListener('load', () => {
				const json = xhr.response || JSON.parse(xhr.responseText || '{}');
				if (xhr.status >= 200 && xhr.status < 300 && json && json.ok) {
					updateEvidenceUploadProgress(100, 'Upload concluído.');
					resolve(json);
					return;
				}
				reject(new Error((json && json.error) || 'Falha ao enviar evidências'));
			});

			xhr.addEventListener('error', () => reject(new Error('Falha de rede durante o upload.')));
			xhr.addEventListener('abort', () => reject(new Error('Upload cancelado.')));
			xhr.send(formData);
		});
	}

	function getEvidenceConfig(inputId){
		return EVIDENCE_INPUT_CONFIG.find((item) => item.inputId === inputId) || null;
	}

	function removeEvidenceFile(inputId, index){
		const files = Array.from(getEvidenceFiles(inputId));
		if (index < 0 || index >= files.length) return;
		files.splice(index, 1);
		evidenceFilesState[inputId] = files;
		syncEvidenceInputFiles(inputId);
		renderEvidenceFiles(inputId);
	}

	function openEvidenceFilePreview(file){
		if (!file) return;
		const url = URL.createObjectURL(file);
		window.open(url, '_blank', 'noopener');
		window.setTimeout(() => {
			try { URL.revokeObjectURL(url); } catch (_) {}
		}, 60_000);
	}

	function getEvidenceFiles(inputId){
		return Array.isArray(evidenceFilesState[inputId]) ? evidenceFilesState[inputId] : [];
	}

	function revokeEvidencePreviewUrls(inputId){
		(evidencePreviewUrls[inputId] || []).forEach((url) => {
			try {
				URL.revokeObjectURL(url);
			} catch (_) {}
		});
		evidencePreviewUrls[inputId] = [];
	}

	function syncEvidenceInputFiles(inputId){
		const input = document.getElementById(inputId);
		if (!input || typeof DataTransfer === 'undefined') return;
		const dataTransfer = new DataTransfer();
		getEvidenceFiles(inputId).forEach((file) => dataTransfer.items.add(file));
		input.files = dataTransfer.files;
	}

	function mergeEvidenceFiles(currentFiles, incomingFiles){
		const merged = Array.from(currentFiles || []);
		Array.from(incomingFiles || []).forEach((file) => {
			if (!isAcceptedEvidenceFile(file)) return;
			const alreadyIncluded = merged.some((current) => (
				current.name === file.name &&
				current.size === file.size &&
				current.lastModified === file.lastModified
			));
			if (!alreadyIncluded) merged.push(file);
		});
		return merged;
	}

	function renderEvidenceFiles(inputId){
		const config = getEvidenceConfig(inputId);
		if (!config) return;
		const files = getEvidenceFiles(inputId);
		const countEl = document.getElementById(config.countId);
		const previewEl = document.getElementById(config.previewId);
		const clearBtn = document.getElementById(config.clearId);
		const zone = document.getElementById(config.zoneId);

		if (countEl) {
			countEl.textContent = `${files.length} ${files.length === 1 ? 'item' : 'itens'}`;
		}
		if (clearBtn) {
			clearBtn.classList.toggle('hidden', files.length === 0);
		}
		if (zone) {
			zone.classList.toggle('border-primary', files.length > 0);
			zone.classList.toggle('bg-primary/5', files.length > 0);
		}
		if (!previewEl) return;

		revokeEvidencePreviewUrls(inputId);
		previewEl.innerHTML = '';

		if (!files.length) {
			const empty = document.createElement('div');
			empty.className = 'col-span-full rounded-lg border border-dashed border-base-300 px-3 py-4 text-center text-xs text-base-content/60';
			empty.textContent = 'Nenhum arquivo selecionado.';
			previewEl.appendChild(empty);
			return;
		}

		files.forEach((file, index) => {
			const card = document.createElement('div');
			card.className = 'rounded-lg overflow-hidden border border-base-300 bg-base-100';

			const mediaWrap = document.createElement('div');
			mediaWrap.className = 'aspect-square bg-neutral/10 flex items-center justify-center overflow-hidden';
			const previewUrl = URL.createObjectURL(file);
			evidencePreviewUrls[inputId] = evidencePreviewUrls[inputId] || [];
			evidencePreviewUrls[inputId].push(previewUrl);

			if (/^image\//i.test(String(file.type || ''))) {
				const img = document.createElement('img');
				img.src = previewUrl;
				img.alt = file.name;
				img.className = 'w-full h-full object-cover';
				img.loading = 'lazy';
				mediaWrap.appendChild(img);
			} else {
				const video = document.createElement('video');
				video.src = previewUrl;
				video.className = 'w-full h-full object-cover';
				video.muted = true;
				video.playsInline = true;
				video.preload = 'metadata';
				mediaWrap.appendChild(video);
			}

			const meta = document.createElement('div');
			meta.className = 'px-2 py-2';
			const name = document.createElement('p');
			name.className = 'text-[11px] leading-tight break-all';
			name.textContent = file.name;
			meta.appendChild(name);

			const actions = document.createElement('div');
			actions.className = 'mt-2 flex items-center gap-2';
			const viewBtn = document.createElement('button');
			viewBtn.type = 'button';
			viewBtn.className = 'btn btn-xs btn-outline';
			viewBtn.textContent = 'Ver';
			viewBtn.addEventListener('click', (event) => {
				event.preventDefault();
				event.stopPropagation();
				openEvidenceFilePreview(file);
			});
			const removeBtn = document.createElement('button');
			removeBtn.type = 'button';
			removeBtn.className = 'btn btn-xs btn-error btn-outline';
			removeBtn.textContent = 'Remover';
			removeBtn.addEventListener('click', (event) => {
				event.preventDefault();
				event.stopPropagation();
				removeEvidenceFile(inputId, index);
			});
			actions.appendChild(viewBtn);
			actions.appendChild(removeBtn);
			meta.appendChild(actions);

			card.appendChild(mediaWrap);
			card.appendChild(meta);
			previewEl.appendChild(card);
		});
	}

	function setEvidenceFiles(inputId, incomingFiles, options = {}){
		const { append = true } = options;
		const nextFiles = append
			? mergeEvidenceFiles(getEvidenceFiles(inputId), incomingFiles)
			: mergeEvidenceFiles([], incomingFiles);
		evidenceFilesState[inputId] = nextFiles;
		syncEvidenceInputFiles(inputId);
		renderEvidenceFiles(inputId);
	}

	function clearEvidenceField(inputId){
		evidenceFilesState[inputId] = [];
		syncEvidenceInputFiles(inputId);
		const input = document.getElementById(inputId);
		if (input) input.value = '';
		renderEvidenceFiles(inputId);
	}

	function initializeEvidenceUploadUi(){
		const desktopDropEnabled = isDesktopDropEnabled();
		EVIDENCE_INPUT_CONFIG.forEach((config) => {
			evidenceFilesState[config.inputId] = getEvidenceFiles(config.inputId);
			renderEvidenceFiles(config.inputId);

			const input = document.getElementById(config.inputId);
			const zone = document.getElementById(config.zoneId);
			const clearBtn = document.getElementById(config.clearId);
			const clickArea = zone?.querySelector('.rounded-xl');

			input?.addEventListener('change', () => {
				setEvidenceFiles(config.inputId, input.files, { append: true });
			});

			clickArea?.addEventListener('click', (event) => {
				if (event.target.closest('input, button, a, video')) return;
				input?.click();
			});

			clearBtn?.addEventListener('click', () => {
				clearEvidenceField(config.inputId);
			});

			if (!zone || !desktopDropEnabled) return;

			['dragenter', 'dragover'].forEach((eventName) => {
				zone.addEventListener(eventName, (event) => {
					event.preventDefault();
					zone.classList.add('border-primary', 'bg-primary/10');
				});
			});

			['dragleave', 'dragend', 'drop'].forEach((eventName) => {
				zone.addEventListener(eventName, (event) => {
					event.preventDefault();
					zone.classList.remove('bg-primary/10');
					if (!getEvidenceFiles(config.inputId).length) {
						zone.classList.remove('border-primary', 'bg-primary/5');
					}
				});
			});

			zone.addEventListener('drop', (event) => {
				const droppedFiles = Array.from(event.dataTransfer?.files || []);
				if (!droppedFiles.length) return;
				setEvidenceFiles(config.inputId, droppedFiles, { append: true });
			});
		});
	}

	function openEvidenceModal(folderPath, bqr){
		const modal = document.getElementById('evidence-modal');
		if (!modal) return;
		const idLabel = document.getElementById('evidence-id-label');
		const folderLabel = document.getElementById('evidence-folder-path');
		completionState.folder = folderPath || completionState.folder;
		applyEvidenceModalProfile();
		hideEvidenceUploadProgress();
		clearEvidenceInputs();
		if (idLabel) idLabel.textContent = bqr || '-';
		if (folderLabel) folderLabel.textContent = folderPath || '-';
		if (typeof modal.showModal === 'function') {
			modal.showModal();
			modal.classList.add('modal-open');
		}
	}

	function closeEvidenceModal(){
		const modal = document.getElementById('evidence-modal');
		if (!modal) return;
		try {
			if (typeof modal.close === 'function' && modal.open) {
				modal.close();
			}
		} catch(_) {}
		modal.classList.remove('modal-open');
		hideEvidenceUploadProgress();
	}

	function clearEvidenceInputs(){
		EVIDENCE_INPUT_CONFIG.forEach((config) => clearEvidenceField(config.inputId));
	}

	// Expose a safe navigator to return to start from outside handlers
	function navigateToStart(){
		closeReviewModal();
		goToStartScreen();
	}
	window.__navigateToStart = navigateToStart;

	async function createEvidenceFolderAndOpenModal(triggerButton){
		const bqr = String(completionState.bqr || window.__lastGeneratedId?.bqr || '').trim();
		const tipo_id = String(completionState.tipoId || window.__lastGeneratedId?.tipo_id || '').trim();
		if (!bqr) {
			notify('warning', 'Nenhum ID gerado para criar pasta de evidências.');
			return;
		}
		if (completionState.folder) {
			openPreparedEvidenceFlow(completionState.folder, bqr);
			return;
		}
		const btn = triggerButton || null;
		if (btn) btn.disabled = true;
		try {
			const response = await fetch(ID_EVIDENCE_CREATE_URL, {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ bqr, tipo_id })
			});
			const json = await response.json().catch(() => ({ ok: false }));
			if (!response.ok || !json.ok) {
				throw new Error((json && json.error) || 'Falha ao criar pasta de evidências');
			}
			completionState.folder = json.folder || '';
			window.__lastGeneratedId = {
				bqr,
				tipo_id,
				record_id: Number(completionState.recordId || window.__lastGeneratedId?.record_id || 0),
				folder: completionState.folder,
			};
			notify('success', `${json.exists ? 'Pasta localizada' : 'Pasta criada'}: ${json.folder}`);
			openPreparedEvidenceFlow(json.folder, bqr);
		} catch (err) {
			notify('error', `Erro ao criar pasta: ${err && err.message ? err.message : String(err)}`);
		} finally {
			if (btn) btn.disabled = false;
		}
	}

	function handleReviewModalClosed(){
		if (suppressReviewPendingNotice) {
			suppressReviewPendingNotice = false;
			return;
		}
		if (!hasPendingEvidence()) return;
		showPendingEvidenceFeedback();
		goToStartScreen();
	}

	function handleEvidenceModalClosed(){
		hideEvidenceUploadProgress();
		if (suppressEvidencePendingNotice) {
			suppressEvidencePendingNotice = false;
			return;
		}
		if (!hasPendingEvidence()) return;
		showPendingEvidenceFeedback();
		goToStartScreen();
	}

	// Start flow: set type and go to Marca screen
	function startFlow(type){
		closeReviewModal();
		flowType = type; // 'peca_inteira' | 'melhoria' | 'sub_parte'
		window.__flowType = type;
		selectedBrand = null;
		selectedCar = null;
		selectedVersion = null;
		selectedPeca = null;
		selectedSubPeca = null;
		window.__selectedPeca = null;
		window.__selectedSubPeca = null;
		updateBrandOptionsByFlow();
		stack.length = 0;
		show('screen-marca');
		stack.push('screen-marca');
	}

	function back(){
		stack.pop();
		const last = stack[stack.length-1];
		show(last || null);
	}

	// Render cars based on selected brand
	let selectedBrand = null;
	let selectedCar = null;
	let selectedVersion = null;
	let selectedPeca = null;
	let selectedSubPeca = null;
	let allPecas = []; // Store all parts for the current selection
	let currentPage = 1;
	let allSubPecas = [];
	let currentSubPage = 1;
	const itemsPerPage = 50;
	const subItemsPerPage = 30;

	const failureModes = {
		'APARENCIA': [
			'AMASSADO', 'CONTAMINAÇÃO', 'DANIFICADO', 'DEFORMADO',
			'MANCHADO', 'RISCADO', 'MOLHADO', 'DEFEITO DE PINTURA'
		],
		'FUNCIONALIDADE': [
			'MAL FUNCIONAMENTO', 'OXIDADO', 'RUIDO', 'TRINCA',
			'FALHA DE VEDAÇÃO', 'OBJETO SOLTO', 'NÃO FUNCIONA',
			'QUEBRADO', 'ROMPIDO'
		],
		'MONTABILIDADE': [
			'NÃO É POSSIVEL MONTAR', 'DESALINHADO', 'SOLTO',
			'BAIXA RETENÇÃO', 'MODELO DIFERENTE', 'FALTANDO',
			'GAP', 'FLUSH'
		]
	};

	function renderCars(){
		const container = document.getElementById('list-carro');
		if (!container) return;
		container.innerHTML = '';
		const cars = CAR_BY_BRAND[selectedBrand] || [];
		if (!cars.length){
			const empty = document.createElement('div');
			empty.className = 'alert';
			empty.textContent = 'Nenhum carro disponível para a marca selecionada.';
			container.appendChild(empty);
			return;
		}
		cars.forEach(name => {
			const btn = document.createElement('button');
			btn.type = 'button';
			btn.className = 'rid-tile';
			btn.addEventListener('click', () => {
				selectedCar = name;
				selectedJobTable = '';
				renderVersions();
				advance('screen-versao');
			});
			const imgSrc = getCarImageSrc(name);
			const media = document.createElement('span');
			media.className = 'rid-tile-media';
			if (imgSrc){
				const img = document.createElement('img');
				img.src = imgSrc;
				img.alt = '';
				img.loading = 'lazy';
				img.decoding = 'async';
				img.onerror = () => {
					img.remove();
					media.classList.add('is-empty');
				};
				media.appendChild(img);
			} else {
				media.classList.add('is-empty');
			}
			const fallback = document.createElement('i');
			fallback.className = 'bi bi-car-front rid-tile-fallback';
			fallback.setAttribute('aria-hidden', 'true');
			media.appendChild(fallback);
			btn.appendChild(media);
			const label = document.createElement('span');
			label.className = 'rid-tile-label';
			label.textContent = name;
			btn.appendChild(label);
			const carStatus = CAR_STATUS_BY_NAME.get(jobSelectionKey(selectedBrand, name, '')) || 'producao';
			if (window.QAPPJobStatus?.createBadge) btn.appendChild(window.QAPPJobStatus.createBadge(carStatus));
			container.appendChild(btn);
		});
	}

	function renderVersions(){
		const container = document.getElementById('list-versao');
		if (!container) return;
		container.innerHTML = ''; // Clear previous versions
		const versions = VERSIONS_BY_CAR[selectedCar] || [];
		if (!versions.length){
			const empty = document.createElement('div');
			empty.className = 'alert';
			empty.textContent = 'Nenhuma versão disponível para o carro selecionado.';
			container.appendChild(empty);
			return;
		}
		versions.forEach(v => {
			const btn = document.createElement('button');
			btn.type = 'button';
			btn.className = 'rid-version';
			btn.textContent = v;
			const versionIcon = document.createElement('i');
			versionIcon.className = 'bi bi-layers';
			versionIcon.setAttribute('aria-hidden', 'true');
			btn.prepend(versionIcon);
			const versionStatus = VERSION_STATUS_BY_SELECTION.get(jobSelectionKey(selectedBrand, selectedCar, v)) || 'producao';
			if (window.QAPPJobStatus?.createBadge) btn.appendChild(window.QAPPJobStatus.createBadge(versionStatus));
			btn.addEventListener('click', () => {
				selectedVersion = v;
				selectedJobTable = JOB_TABLE_BY_SELECTION.get(jobSelectionKey(selectedBrand, selectedCar, v)) || '';
				renderPecas();
				advance('screen-peca');
			});
			container.appendChild(btn);
		});
	}

	function renderPaginationControls(totalItems) {
		const paginationContainer = document.getElementById('pagination-peca');
		if (!paginationContainer) return;
		paginationContainer.innerHTML = '';

		const totalPages = Math.ceil(totalItems / itemsPerPage);
		if (totalPages <= 1) return;

		const wrapper = document.createElement('div');
		wrapper.className = 'join';

		const prevButton = document.createElement('button');
		prevButton.textContent = '«';
		prevButton.className = 'join-item btn';
		if (currentPage === 1) {
			prevButton.classList.add('btn-disabled');
		}
		prevButton.addEventListener('click', () => {
			if (currentPage > 1) {
				currentPage--;
				displayPecas();
			}
		});
		wrapper.appendChild(prevButton);

		const pageSelector = document.createElement('select');
		pageSelector.className = 'join-item select select-bordered';
		for (let i = 1; i <= totalPages; i++) {
			const option = document.createElement('option');
			option.value = i;
			option.textContent = `Página ${i} de ${totalPages}`;
			if (i === currentPage) {
				option.selected = true;
			}
			pageSelector.appendChild(option);
		}
		pageSelector.addEventListener('change', (e) => {
			currentPage = parseInt(e.target.value, 10);
			displayPecas();
		});
		wrapper.appendChild(pageSelector);

		const nextButton = document.createElement('button');
		nextButton.textContent = '»';
		nextButton.className = 'join-item btn';
		if (currentPage === totalPages) {
			nextButton.classList.add('btn-disabled');
		}
		nextButton.addEventListener('click', () => {
			if (currentPage < totalPages) {
				currentPage++;
				displayPecas();
			}
		});
		wrapper.appendChild(nextButton);

		paginationContainer.appendChild(wrapper);
	}

	function displayPecas() {
		const container = document.getElementById('list-peca');
		const searchInput = document.getElementById('search-peca');
		if (!container || !searchInput) return;

		const searchTerm = searchInput.value.toLowerCase().trim();
		const filteredPecas = allPecas.filter(row => {
			const pn = (row.part_number || row['part_number'] || '').toLowerCase();
			const name = (row.part_name || row.part_name_eng || '').toLowerCase();
			return pn.includes(searchTerm) || name.includes(searchTerm);
		});

		container.innerHTML = ''; // Clear previous items
		const resultCount = document.getElementById('result-count-peca');
		if (resultCount) resultCount.textContent = filteredPecas.length ? `${filteredPecas.length} peça(s)` : '';

		const startIndex = (currentPage - 1) * itemsPerPage;
		const endIndex = startIndex + itemsPerPage;
		const paginatedItems = filteredPecas.slice(startIndex, endIndex);


		if (!paginatedItems.length) {
			const empty = document.createElement('div');
			empty.className = 'alert';
			empty.textContent = 'Nenhuma peça encontrada com o termo pesquisado.';
			container.appendChild(empty);
			renderPaginationControls(0);
			return;
		}

		const brandName = (selectedBrand || '').charAt(0).toUpperCase() + (selectedBrand || '').slice(1);
		paginatedItems.forEach(row => {
			const pn = row.part_number || row['part_number'] || '—';
			const name = row.part_name || row.part_name_eng || '—';
			let foto = row.imagem_url;
			if (typeof foto === 'string') {
				foto = foto.trim();
			}
			if (!foto || foto === '-' || foto === '—' || foto === '') {
				foto = null;
			}
			const card = document.createElement('div');
			card.className = 'rid-part';
			const thumb = document.createElement('div');
			thumb.className = 'rid-part-thumb';
			const showNoPhoto = () => {
				thumb.replaceChildren();
				thumb.title = 'Sem foto';
				const noPhoto = document.createElement('i');
				noPhoto.className = 'bi bi-image';
				noPhoto.setAttribute('aria-hidden', 'true');
				thumb.appendChild(noPhoto);
			};
			if (foto) {
				const photo = document.createElement('img');
				photo.src = foto.startsWith('http') ? foto : `/${foto}`;
				photo.alt = name;
				photo.loading = 'lazy';
				photo.decoding = 'async';
				photo.onerror = showNoPhoto;
				thumb.appendChild(photo);
			} else {
				showNoPhoto();
			}
			const info = document.createElement('div');
			info.className = 'rid-part-info';
			[['rid-part-pn', pn], ['rid-part-name', name]].forEach(([className, value]) => {
				const line = document.createElement('div');
				line.className = className;
				line.title = value;
				line.textContent = value;
				info.appendChild(line);
			});
			const meta = document.createElement('div');
			meta.className = `rid-part-meta${row.isNacional ? ' is-nacional' : ''}`;
			meta.dataset.pnOrigin = '';
			meta.textContent = `${row.isNacional ? 'NACIONAL' : brandName} • ${selectedCar}`;
			info.appendChild(meta);
			const choose = document.createElement('button');
			choose.type = 'button';
			choose.className = 'btn btn-primary btn-sm';
			choose.textContent = 'Selecionar';
			choose.addEventListener('click', () => {
				selectedPeca = row; // Store the selected part data
				window.__selectedPeca = row;
				if (isSubparteFlow()) {
					selectedSubPeca = null;
					window.__selectedSubPeca = null;
					renderSubPecas();
					advance('screen-subpeca');
					return;
				}
				advance('screen-form');
			});
			card.append(thumb, info, choose);
			container.appendChild(card);
		});

		renderPaginationControls(filteredPecas.length);
	}

	function renderForm() {
		if (!selectedPeca) return;
		if (isSubparteFlow() && !selectedSubPeca) return;

		// Set current date
		const today = new Date();
		const formattedDate = today.toLocaleDateString('pt-BR');
		document.getElementById('form-data').value = formattedDate;

		// Set selections
		const sourcePart = isSubparteFlow() ? selectedSubPeca : selectedPeca;
		const brandDisplay = selectedPeca.isNacional ? 'NACIONAL' : ((selectedBrand || '').charAt(0).toUpperCase() + (selectedBrand || '').slice(1));
		document.getElementById('form-marca').value = brandDisplay;
		// For Sub-Parte keep the selected subpart model, for other flows keep selected vehicle version
		document.getElementById('form-modelo').value = isSubparteFlow() ? (sourcePart?.modelo || getSelectedModelLabel() || '') : (getSelectedModelLabel() || '');
		document.getElementById('form-part-number').value = sourcePart?.part_number || sourcePart?.['part_number'] || selectedPeca.part_number || selectedPeca['part_number'] || '—';
		document.getElementById('form-part-name').value = sourcePart?.part_name || sourcePart?.part_name_eng || selectedPeca.part_name || selectedPeca.part_name_eng || '—';

		const subWrap = document.getElementById('form-subparte-selected');
		const subNumberInput = document.getElementById('form-sub-number');
		const subNameInput = document.getElementById('form-sub-name');
		const detailsSection = document.getElementById('form-details-section');
		const subparteSection = document.getElementById('form-subparte-section');
		const isSub = isSubparteFlow();
		subWrap?.classList.toggle('hidden', !isSub);
		detailsSection?.classList.toggle('hidden', isSub);
		subparteSection?.classList.toggle('hidden', !isSub);
		if (subNumberInput) subNumberInput.value = isSub ? (sourcePart?.sub_number || '—') : '';
		if (subNameInput) subNameInput.value = isSub ? (sourcePart?.sub_name || '—') : '';

		updateFlowSummary();
	}

	function renderPecas(){
		const container = document.getElementById('list-peca');
		if (!container) return;
		container.innerHTML = '<span class="loading loading-spinner"></span>'; // Show loader
		const loadingCount = document.getElementById('result-count-peca');
		if (loadingCount) loadingCount.textContent = '';
		allPecas = []; // Reset parts list
		currentPage = 1; // Reset to first page
		const searchInput = document.getElementById('search-peca');
		if(searchInput) searchInput.value = '';


		const tableName = getJobTableName();
		if (!tableName){
			const err = document.createElement('div');
			err.className = 'alert alert-error';
			err.textContent = 'Não foi possível determinar a tabela do JOB para esta seleção.';
			container.innerHTML = '';
			container.appendChild(err);
			return;
		}

		const ncCandidatesByBrand = {
			chery: ['job_nc_chery', 'job_chery_nc'],
			changan: ['job_nc_changan', 'job_changan_nc'],
			hyundai: ['job_hyundai_nc'],
		};
		const ncTableNames = (ncCandidatesByBrand[selectedBrand] || []).filter(Boolean);
		const tableNames = [tableName, ...ncTableNames];
		const normalizeSelectionKey = (value) => String(value || '')
			.toLowerCase()
			.normalize('NFD')
			.replace(/[\u0300-\u036f]/g, '')
			.replace(/\s+/g, '_')
			.replace(/\-+/g, '_')
			.replace(/[()]/g, '')
			.replace(/__+/g, '_')
			.trim();
		const buildSelectionKeys = (value) => {
			const normalized = normalizeSelectionKey(value);
			if (!normalized) return new Set();
			const compact = normalized.replace(/_/g, '');
			return new Set([normalized, compact].filter(Boolean));
		};
		const hasSelectionKeyMatch = (rowKeys, selectedKeys) => {
			if (!rowKeys.size || !selectedKeys.size) return true;
			for (const key of rowKeys) {
				if (selectedKeys.has(key)) return true;
			}
			return false;
		};
		const selectedCarKeys = buildSelectionKeys(selectedCar);
		const selectedVersionKeys = new Set(
			[selectedVersion, getSelectedModelLabel()]
				.flatMap((value) => Array.from(buildSelectionKeys(value)))
				.filter(Boolean)
		);
		const ncMatchesSelection = (item) => {
			const rowCarKeys = buildSelectionKeys(item.carro || item.modelo || item.titulo_op || '');
			if (!hasSelectionKeyMatch(rowCarKeys, selectedCarKeys)) return false;
			const rowVersionKeys = buildSelectionKeys(item.versao || '');
			if (!hasSelectionKeyMatch(rowVersionKeys, selectedVersionKeys)) return false;
			return true;
		};

		const fetchRows = (tbl) => fetch(`/banco-dados/api/tabela/${encodeURIComponent(tbl)}/rows?limit=0`)
			.then((res) => {
				if (!res.ok) throw new Error(`Erro HTTP ${res.status}`);
				return res.json();
			})
			.then((data) => ({ table: tbl, items: Array.isArray(data.items) ? data.items : [] }));

		Promise.allSettled(tableNames.map((tbl) => fetchRows(tbl)))
			.then((results) => {
				if (!results.length || results[0].status !== 'fulfilled') {
					throw new Error('Falha ao carregar peças do JOB para a versão selecionada.');
				}

				const mergedItems = [];
				results.forEach((entry) => {
					if (entry.status !== 'fulfilled') return;
					const sourceItems = entry.value.items || [];
					const itemsForSelection = ncTableNames.includes(entry.value.table)
						? sourceItems.filter(ncMatchesSelection)
						: sourceItems;
					mergedItems.push(...itemsForSelection);
				});

				const seenPartNumbers = new Set();
				const items = [];
				mergedItems.forEach((item) => {
					const pn = String(item.part_number || item['part_number'] || '').trim().toUpperCase();
					if (!pn) {
						items.push(item);
						return;
					}
					if (seenPartNumbers.has(pn)) return;
					seenPartNumbers.add(pn);
					items.push(item);
				});

				if (!items.length){
					container.innerHTML = '';
					const empty = document.createElement('div');
					empty.className = 'alert';
					empty.textContent = 'Nenhuma peça disponível para a versão selecionada.';
					container.appendChild(empty);
					return;
				}

				// Check for national parts
				const partNumbers = items
					.map(it => it.part_number || it['part_number'])
					.filter(pn => pn); // Ensure no null/undefined/empty strings are sent

				if (partNumbers.length === 0) {
					allPecas = items.map(it => ({ ...it, isNacional: false }));
					displayPecas();
					return;
				}

				return fetch('/banco-dados/api/check-nacionais', {
					method: 'POST',
					headers: { 'Content-Type': 'application/json' },
					body: JSON.stringify({ part_numbers: partNumbers })
				})
				.then(res => res.json())
				.then(nacionalData => {
					// O servidor devolve o PN normalizado (sem espaços, maiúsculo); vale para JOB e peças não cadastradas.
					const nacionais = new Set((nacionalData.nacionais || []).map(pn => String(pn || '').trim().toUpperCase()));
					allPecas = items.map(it => ({
						...it,
						isNacional: nacionais.has(String(it.part_number || it['part_number'] || '').trim().toUpperCase())
					}));
					displayPecas(); // Initial render
				});
			})
			.catch(err => {
				container.innerHTML = '';
				const e = document.createElement('div');
				e.className = 'alert alert-error';
				e.textContent = 'Falha ao carregar peças: ' + (err && err.message ? err.message : String(err));
				container.appendChild(e);
			});
	}

	function renderSubPaginationControls(totalItems){
		const paginationContainer = document.getElementById('pagination-subpeca');
		if (!paginationContainer) return;
		paginationContainer.innerHTML = '';
		const totalPages = Math.ceil(totalItems / subItemsPerPage);
		if (totalPages <= 1) return;

		const wrapper = document.createElement('div');
		wrapper.className = 'join';

		const prevButton = document.createElement('button');
		prevButton.textContent = '«';
		prevButton.className = 'join-item btn';
		if (currentSubPage === 1) prevButton.classList.add('btn-disabled');
		prevButton.addEventListener('click', () => {
			if (currentSubPage <= 1) return;
			currentSubPage -= 1;
			displaySubPecas();
		});
		wrapper.appendChild(prevButton);

		const pageSelector = document.createElement('select');
		pageSelector.className = 'join-item select select-bordered';
		for (let i = 1; i <= totalPages; i += 1) {
			const option = document.createElement('option');
			option.value = String(i);
			option.textContent = `Página ${i} de ${totalPages}`;
			if (i === currentSubPage) option.selected = true;
			pageSelector.appendChild(option);
		}
		pageSelector.addEventListener('change', (event) => {
			currentSubPage = parseInt(event.target.value, 10) || 1;
			displaySubPecas();
		});
		wrapper.appendChild(pageSelector);

		const nextButton = document.createElement('button');
		nextButton.textContent = '»';
		nextButton.className = 'join-item btn';
		if (currentSubPage >= totalPages) nextButton.classList.add('btn-disabled');
		nextButton.addEventListener('click', () => {
			if (currentSubPage >= totalPages) return;
			currentSubPage += 1;
			displaySubPecas();
		});
		wrapper.appendChild(nextButton);

		paginationContainer.appendChild(wrapper);
	}

	function displaySubPecas(){
		const container = document.getElementById('list-subpeca');
		const searchInput = document.getElementById('search-subpeca');
		if (!container || !searchInput) return;

		const term = String(searchInput.value || '').trim().toLowerCase();
		const filtered = allSubPecas.filter((item) => {
			const subNumber = String(item.sub_number || '').toLowerCase();
			const subName = String(item.sub_name || '').toLowerCase();
			const model = String(item.modelo || '').toLowerCase();
			return !term || subNumber.includes(term) || subName.includes(term) || model.includes(term);
		});

		container.innerHTML = '';
		const startIndex = (currentSubPage - 1) * subItemsPerPage;
		const pageItems = filtered.slice(startIndex, startIndex + subItemsPerPage);
		if (!pageItems.length) {
			const empty = document.createElement('div');
			empty.className = 'alert';
			empty.textContent = 'Nenhuma sub peça encontrada para os filtros selecionados.';
			container.appendChild(empty);
			renderSubPaginationControls(0);
			return;
		}

		pageItems.forEach((item) => {
			const card = document.createElement('div');
			card.className = 'rid-part';
			const thumb = document.createElement('div');
			thumb.className = 'rid-part-thumb';
			const showNoPhoto = () => {
				thumb.replaceChildren();
				thumb.title = 'Sem foto';
				const noPhoto = document.createElement('i');
				noPhoto.className = 'bi bi-image';
				noPhoto.setAttribute('aria-hidden', 'true');
				thumb.appendChild(noPhoto);
			};
			if (item.foto_url) {
				const photo = document.createElement('img');
				photo.src = item.foto_url;
				photo.alt = item.sub_name || 'Sub peça';
				photo.loading = 'lazy';
				photo.decoding = 'async';
				photo.onerror = showNoPhoto;
				thumb.appendChild(photo);
			} else {
				showNoPhoto();
			}
			const info = document.createElement('div');
			info.className = 'rid-part-info';
			[['rid-part-pn', item.sub_number || '—'], ['rid-part-name', item.sub_name || '—']].forEach(([className, value]) => {
				const line = document.createElement('div');
				line.className = className;
				line.title = value;
				line.textContent = value;
				info.appendChild(line);
			});
			const meta = document.createElement('div');
			meta.className = 'rid-part-meta';
			meta.textContent = item.modelo || '—';
			info.appendChild(meta);
			const choose = document.createElement('button');
			choose.type = 'button';
			choose.className = 'btn btn-primary btn-sm';
			choose.textContent = 'Selecionar';
			choose.addEventListener('click', () => {
				selectedSubPeca = item;
				window.__selectedSubPeca = item;
				advance('screen-form');
			});
			card.append(thumb, info, choose);
			container.appendChild(card);
		});

		renderSubPaginationControls(filtered.length);
	}

	function renderSubPecas(){
		const container = document.getElementById('list-subpeca');
		if (!container) return;
		const partNumber = String(selectedPeca?.part_number || selectedPeca?.['part_number'] || '').trim();
		if (!partNumber) {
			container.innerHTML = '';
			const empty = document.createElement('div');
			empty.className = 'alert alert-warning';
			empty.textContent = 'Selecione uma peça antes de escolher a Sub Peça.';
			container.appendChild(empty);
			return;
		}

		container.innerHTML = '<span class="loading loading-spinner"></span>';
		allSubPecas = [];
		currentSubPage = 1;
		const searchInput = document.getElementById('search-subpeca');
		if (searchInput) searchInput.value = '';

		const url = new URL(ID_SUBPARTES_LIST_URL, window.location.origin);
		url.searchParams.set('part_number', partNumber);
		url.searchParams.set('marca', selectedBrand || '');
		url.searchParams.set('limit', '200');

		fetch(url.toString(), { headers: { Accept: 'application/json' } })
			.then((res) => {
				if (!res.ok) throw new Error(`Erro HTTP ${res.status}`);
				return res.json();
			})
			.then((payload) => {
				if (!payload || !payload.ok) {
					throw new Error(payload?.error || 'Falha ao carregar Sub Peças.');
				}
				allSubPecas = Array.isArray(payload.items) ? payload.items : [];
				if (!allSubPecas.length) {
					container.innerHTML = '';
					const empty = document.createElement('div');
					empty.className = 'alert';
					empty.textContent = 'Nenhuma sub peça cadastrada para a peça selecionada.';
					container.appendChild(empty);
					renderSubPaginationControls(0);
					return;
				}
				displaySubPecas();
			})
			.catch((err) => {
				container.innerHTML = '';
				const fail = document.createElement('div');
				fail.className = 'alert alert-error';
				fail.textContent = `Falha ao carregar Sub Peças: ${err && err.message ? err.message : String(err)}`;
				container.appendChild(fail);
			});
	}

	function wireStartButtons(){
		const a = document.getElementById('btn-peca-inteira');
		const b = document.getElementById('btn-melhoria-peca');
		const c = document.getElementById('btn-sub-parte');
		if (!a || !b || !c){
			console.warn('Start buttons not found; delaying binding...');
			return false;
		}
		a.addEventListener('click', (ev)=>{ ev.preventDefault(); console.debug('Start: Peça Inteira'); startFlow('peca_inteira'); });
		b.addEventListener('click', (ev)=>{ ev.preventDefault(); console.debug('Start: Melhoria'); startFlow('melhoria'); });
		c.addEventListener('click', (ev)=>{ ev.preventDefault(); console.debug('Start: Sub-Parte'); startFlow('sub_parte'); });
		return true;
	}

	// Wire back buttons
	document.getElementById('back-marca')?.addEventListener('click', () => {
		navigateToStart();
	});
	document.getElementById('back-carro')?.addEventListener('click', back);
	document.getElementById('back-versao')?.addEventListener('click', back);
	document.getElementById('back-peca')?.addEventListener('click', back);
	document.getElementById('back-subpeca')?.addEventListener('click', back);
	document.getElementById('back-form')?.addEventListener('click', back);

	// Wire search for pecas
	document.getElementById('search-peca')?.addEventListener('input', () => {
		currentPage = 1; // Reset to first page on new search
		displayPecas();
	});
	document.getElementById('search-subpeca')?.addEventListener('input', () => {
		currentSubPage = 1;
		displaySubPecas();
	});

	function wireFormDetails() {
		const grupoFalhaSelect = document.getElementById('form-grupo-falha');
		const modoFalhaSelect = document.getElementById('form-modo-falha');

		if (!grupoFalhaSelect || !modoFalhaSelect) return;

		grupoFalhaSelect.addEventListener('change', () => {
			const selectedGroup = grupoFalhaSelect.value;
			const modes = failureModes[selectedGroup] || [];

			// Clear previous options
			modoFalhaSelect.innerHTML = '';

			if (modes.length > 0) {
				modoFalhaSelect.disabled = false;
				const defaultOption = document.createElement('option');
				defaultOption.textContent = 'Selecione uma opção';
				defaultOption.disabled = true;
				defaultOption.selected = true;
				modoFalhaSelect.appendChild(defaultOption);

				modes.forEach(mode => {
					const option = document.createElement('option');
					option.value = mode;
					option.textContent = mode;
					modoFalhaSelect.appendChild(option);
				});
			} else {
				modoFalhaSelect.disabled = true;
				const defaultOption = document.createElement('option');
				defaultOption.textContent = 'Selecione um grupo primeiro';
				defaultOption.disabled = true;
				defaultOption.selected = true;
				modoFalhaSelect.appendChild(defaultOption);
			}
		});
	}

	// Placeholder forward actions: clicking lists would advance
	function advance(next){
		if (next === 'screen-form') {
			renderForm();
			bindSubmit();
		}
		show(next);
		stack.push(next);
	}

	// Remove temporary dblclick advances to avoid unexpected jumps

	// Brand buttons advance to Carro
	const brandMap = {
		'marca-chery': 'chery',
		'marca-changan': 'changan',
		'marca-hyundai': 'hyundai'
	};
	Object.keys(brandMap).forEach(id => {
		const el = document.getElementById(id);
		if (!el) return;
		el.addEventListener('click', () => {
			if (isSubparteFlow() && brandMap[id] === 'hyundai') {
				notify('warning', 'Solicitação de Sub-Parte disponível apenas para Chery e Changan.');
				return;
			}
			selectedBrand = brandMap[id];
			selectedCar = null;
			selectedVersion = null;
			selectedJobTable = '';
			selectedPeca = null;
			selectedSubPeca = null;
			window.__selectedSubPeca = null;
			renderCars();
			advance('screen-carro');
		});
	});

	// Initialize on load: show start and bind after DOM is ready
	document.addEventListener('DOMContentLoaded', () => {
		loadProcessAvailability();
		show('screen-start');
		updateBrandOptionsByFlow();
		refreshCompletionFeedbackState();
		wireBrandImageFallbacks();
		const ok = wireStartButtons();
		if (!ok){ setTimeout(() => wireStartButtons(), 100); }
		wireFormDetails();
		wireValidationUX();
		// Toggle ABA result textarea when selecting Sim/Não
		const abaSim = document.getElementById('teste-aba-sim');
		const abaNao = document.getElementById('teste-aba-nao');
		const abaWrapper = document.getElementById('aba-resultado-wrapper');
		function updateAbaVisibility() {
			if (abaSim && abaSim.checked) {
				abaWrapper?.classList.remove('hidden');
			} else {
				abaWrapper?.classList.add('hidden');
			}
		}
		abaSim?.addEventListener('change', updateAbaVisibility);
		abaNao?.addEventListener('change', updateAbaVisibility);
		updateAbaVisibility();

		// Review modal actions
		document.getElementById('review-back')?.addEventListener('click', () => {
			closeReviewModal();
			window.__navigateToStart && window.__navigateToStart();
		});
		document.getElementById('review-upload')?.addEventListener('click', () => {
			createEvidenceFolderAndOpenModal(document.getElementById('review-upload'));
		});
		document.getElementById('id-finish-feedback-action')?.addEventListener('click', () => {
			navigateToSentRecord();
		});
		document.getElementById('id-finish-feedback-dismiss')?.addEventListener('click', hideCompletionFeedback);
		const reviewModal = document.getElementById('review-modal');
		reviewModal?.addEventListener('close', handleReviewModalClosed);
		initializeEvidenceUploadUi();

		document.getElementById('evidence-submit')?.addEventListener('click', async () => {
			const btn = document.getElementById('evidence-submit');
			const state = window.__lastGeneratedId || {};
			const bqr = String(state.bqr || '').trim();
			const tipo_id = String(state.tipo_id || '').trim();
			if (!bqr) {
				notify('warning', 'Nenhum ID disponível para upload de evidências.');
				return;
			}

			const activeEvidenceConfig = getActiveEvidenceConfig();
			const total = activeEvidenceConfig.reduce((sum, config) => {
				return sum + getEvidenceFiles(config.inputId).length;
			}, 0);

			if (total === 0) {
				notify('warning', 'Selecione ao menos um arquivo para enviar.');
				return;
			}

			if (btn) btn.disabled = true;
			try {
				updateEvidenceUploadProgress(0, 'Preparando arquivos...');
				const prepared = await buildCompressedEvidencePayload();
				const formData = new FormData();
				formData.append('bqr', bqr);
				formData.append('tipo_id', tipo_id);
				Object.entries(prepared.compressedByField).forEach(([fieldName, files]) => {
					files.forEach((file) => formData.append(fieldName, file));
				});
				const json = await uploadEvidenceFormData(formData);
				const compressionParts = [];
				if (prepared.compressedImagesCount) compressionParts.push(`${prepared.compressedImagesCount} imagem(ns)`);
				if (prepared.compressedVideosCount) compressionParts.push(`${prepared.compressedVideosCount} video(s)`);
				notify('success', `${json.count || total} arquivo(s) enviado(s) com sucesso.${compressionParts.length ? ` ${compressionParts.join(' e ')} foi(ram) reduzido(s).` : ''}`);
				completionState.pendingEvidence = false;
				completionState.uploadCompleted = true;
				completionState.folder = json.folder || completionState.folder;
				showSuccessfulCompletionFeedback(
					bqr,
					json.count || total,
					prepared.compressedImagesCount || 0,
					prepared.compressedVideosCount || 0
				);
				window.__lastGeneratedId = { bqr: '', tipo_id: '', folder: '' };
				clearEvidenceInputs();
				resetFormValues({ keepReview: false });
				suppressEvidencePendingNotice = true;
				navigateToStart();
				setTimeout(() => closeEvidenceModal(), 250);
			} catch (err) {
				notify('error', `Erro no upload: ${err && err.message ? err.message : String(err)}`);
			} finally {
				if (btn) btn.disabled = false;
			}
		});

		const evidenceModal = document.getElementById('evidence-modal');
		evidenceModal?.addEventListener('close', handleEvidenceModalClosed);
		window.addEventListener('pageshow', refreshCompletionFeedbackState);
		document.addEventListener('visibilitychange', () => {
			if (!document.hidden) refreshCompletionFeedbackState();
		});
	});

	function updateFlowSummary(){
		const wrap = document.getElementById('flow-summary');
		const isStart = !document.getElementById('screen-start')?.classList.contains('hidden');
		if (!wrap) return;
		wrap.classList.toggle('hidden', isStart);
		const flowLabel = flowType === 'melhoria'
			? 'Melhoria'
			: (flowType === 'peca_inteira' ? 'Peça Inteira' : (flowType === 'sub_parte' ? 'Sub-Parte' : '—'));
		const brandLabel = selectedBrand ? (selectedBrand.charAt(0).toUpperCase() + selectedBrand.slice(1)) : '—';
		document.getElementById('sum-flow').textContent = `Fluxo: ${flowLabel}`;
		document.getElementById('sum-brand').textContent = `Marca: ${brandLabel}`;
		document.getElementById('sum-car').textContent = `Carro: ${selectedCar || '—'}`;
		document.getElementById('sum-version').textContent = `Versão: ${selectedVersion || '—'}`;
		const pn = selectedPeca?.part_number || selectedPeca?.['part_number'] || '—';
		document.getElementById('sum-part').textContent = `PN: ${pn}`;
		const subBadge = document.getElementById('sum-subpart');
		if (subBadge) {
			const subValue = selectedSubPeca?.sub_number || selectedSubPeca?.sub_name || '—';
			subBadge.textContent = `Sub-Peça: ${subValue}`;
			subBadge.classList.toggle('hidden', !isSubparteFlow());
		}
	}

	function updateStepProgress(activeScreenId){
		const wrap = document.getElementById('flow-progress');
		if (!wrap) return;
		document.getElementById('step-screen-subpeca')?.classList.toggle('hidden', !isSubparteFlow());
		const currentId = screens.includes(activeScreenId) ? activeScreenId : 'screen-start';
		const currentIndex = screenIndex[currentId] ?? 0;
		wrap.classList.toggle('hidden', false);
		screens.forEach((screenId, idx) => {
			const step = document.getElementById(`step-${screenId}`);
			if (!step) return;
			if (screenId === 'screen-subpeca' && !isSubparteFlow()) {
				step.classList.remove('step-primary');
				return;
			}
			step.classList.toggle('step-primary', idx <= currentIndex);
		});
	}

	function wireValidationUX(){
		[
			'form-qtd',
			'form-lote',
			'form-subparte-qtd',
			'form-subparte-lote',
			'form-subparte-motivo',
			'form-onde-encontrou',
			'form-grupo-falha',
			'form-modo-falha',
			'form-descricao-defeito',
			'form-diferenca-ok-ng',
			'form-resultado-aba',
		].forEach((id) => {
			const el = document.getElementById(id);
			if (!el) return;
			el.addEventListener('input', () => clearFieldError(id));
			el.addEventListener('change', () => clearFieldError(id));
		});

		[
			{name: 'onde_encontrado', groupId: 'form-group-onde-encontrado'},
			{name: 'origem_suspeita', groupId: 'form-group-origem-suspeita'},
			{name: 'teste_aba', groupId: 'form-group-teste-aba'},
			{name: 'contencao', groupId: 'form-group-contencao'},
			{name: 'reparo', groupId: 'form-group-reparo'},
		].forEach(({name, groupId}) => {
			document.querySelectorAll(`input[name="${name}"]`).forEach((radio) => {
				radio.addEventListener('change', () => clearRadioGroupError(groupId));
			});
		});
	}

	function wireBrandImageFallbacks(){
		document.querySelectorAll('.js-brand-img').forEach((img)=>{
			img.addEventListener('error', () => img.classList.add('hidden'));
			if (img.complete && !img.naturalWidth) img.classList.add('hidden');
		});
	}
})();

function validateIdForm(payload){
	clearValidationSummary();
	clearAllValidationErrors();
	const errors = [];

	const requiredText = [
		['form-qtd', payload.qtde, 'Quantidade obrigatória e maior que zero.'],
		['form-lote', payload.lote, 'Nº Lote é obrigatório.'],
		['form-descricao-defeito', payload.descricao_problema, 'Descrição do Defeito é obrigatória.'],
		['form-diferenca-ok-ng', payload.diferenca_okng, 'Diferença da Peça OK e NG é obrigatória.'],
	];
	requiredText.forEach(([id, value, message]) => {
		if (!String(value || '').trim()) {
			markFieldError(id, message);
			errors.push(message);
		}
	});

	if (!payload.part_number) {
		const message = 'Part Number é obrigatório.';
		markFieldError('form-part-number', message);
		errors.push(message);
	}

	if (!payload.qtde || Number(payload.qtde) <= 0) {
		const message = 'Quantidade deve ser maior que zero.';
		markFieldError('form-qtd', message);
		errors.push(message);
	}

	if (!payload.predio || /^selecione/i.test(payload.predio)) {
		const message = 'Selecione Onde encontrou.';
		markFieldError('form-onde-encontrou', message);
		errors.push(message);
	}

	if (!payload.grupo_falha || /^selecione/i.test(payload.grupo_falha)) {
		const message = 'Selecione o Grupo de falha.';
		markFieldError('form-grupo-falha', message);
		errors.push(message);
	}

	if (!payload.modo_falha || /^selecione/i.test(payload.modo_falha)) {
		const message = 'Selecione o Modo de falha.';
		markFieldError('form-modo-falha', message);
		errors.push(message);
	}

	if (!payload.local_problema) {
		const message = 'Selecione onde foi encontrado o problema.';
		markRadioGroupError('form-group-onde-encontrado', message);
		errors.push(message);
	}

	if (!payload.origem) {
		const message = 'Selecione a origem suspeita da falha.';
		markRadioGroupError('form-group-origem-suspeita', message);
		errors.push(message);
	}

	if (!payload.teste_aba) {
		const message = 'Informe se foi realizado Teste ABA.';
		markRadioGroupError('form-group-teste-aba', message);
		errors.push(message);
	}

	if (payload.teste_aba === 'SIM' && !String(payload.resultado_aba || '').trim()) {
		const message = 'Resultado do Teste ABA é obrigatório quando a resposta for SIM.';
		markFieldError('form-resultado-aba', message);
		errors.push(message);
	}

	if (!payload.contencao) {
		const message = 'Selecione uma opção de Contenção.';
		markRadioGroupError('form-group-contencao', message);
		errors.push(message);
	}

	if (!payload.reparo) {
		const message = 'Selecione uma opção de Reparo.';
		markRadioGroupError('form-group-reparo', message);
		errors.push(message);
	}

	if (errors.length > 0) {
		showValidationSummary(`Revise os campos obrigatórios (${errors.length} pendências).`);
	}

	return { ok: errors.length === 0, errors };
}

function validateSubparteForm(payload){
	clearValidationSummary();
	clearAllValidationErrors();
	const errors = [];

	if (!String(payload.part_number || '').trim()) {
		const message = 'Part Number é obrigatório.';
		markFieldError('form-part-number', message);
		errors.push(message);
	}

	if (!String(payload.sub_number || '').trim()) {
		const message = 'Sub Number é obrigatório.';
		markFieldError('form-sub-number', message);
		errors.push(message);
	}

	if (!payload.qtd_subparte || Number(payload.qtd_subparte) <= 0) {
		const message = 'Qtd. Sub-Parte deve ser maior que zero.';
		markFieldError('form-subparte-qtd', message);
		errors.push(message);
	}

	if (!String(payload.lote || '').trim()) {
		const message = 'Nº Lote é obrigatório.';
		markFieldError('form-subparte-lote', message);
		errors.push(message);
	}

	if (!String(payload.motivo || '').trim()) {
		const message = 'Motivo é obrigatório.';
		markFieldError('form-subparte-motivo', message);
		errors.push(message);
	}

	if (errors.length > 0) {
		showValidationSummary(`Revise os campos obrigatórios (${errors.length} pendências).`);
	}

	return { ok: errors.length === 0, errors };
}

function markFieldError(id, message){
	const el = document.getElementById(id);
	if (!el) return;
	clearFieldError(id);
	if (el.classList.contains('select')) el.classList.add('select-error');
	else if (el.classList.contains('textarea')) el.classList.add('textarea-error');
	else el.classList.add('input-error');
	el.setAttribute('aria-invalid', 'true');

	const msg = document.createElement('p');
	msg.className = 'text-error text-xs mt-1';
	msg.dataset.errorFor = id;
	msg.textContent = message;
	el.insertAdjacentElement('afterend', msg);
}

function clearFieldError(id){
	const el = document.getElementById(id);
	if (!el) return;
	el.classList.remove('input-error', 'select-error', 'textarea-error');
	el.removeAttribute('aria-invalid');
	document.querySelectorAll(`[data-error-for="${id}"]`).forEach((node) => node.remove());
}

function markRadioGroupError(groupId, message){
	const group = document.getElementById(groupId);
	if (!group) return;
	clearRadioGroupError(groupId);
	group.classList.add('outline', 'outline-2', 'outline-error', 'p-2');
	const msg = document.createElement('p');
	msg.className = 'text-error text-xs mt-2';
	msg.dataset.radioErrorFor = groupId;
	msg.textContent = message;
	group.appendChild(msg);
}

function clearRadioGroupError(groupId){
	const group = document.getElementById(groupId);
	if (!group) return;
	group.classList.remove('outline', 'outline-2', 'outline-error', 'p-2');
	group.querySelectorAll(`[data-radio-error-for="${groupId}"]`).forEach((node) => node.remove());
}

function clearAllValidationErrors(){
	[
		'form-qtd',
		'form-lote',
		'form-subparte-qtd',
		'form-subparte-lote',
		'form-subparte-motivo',
		'form-sub-number',
		'form-sub-name',
		'form-part-number',
		'form-onde-encontrou',
		'form-grupo-falha',
		'form-modo-falha',
		'form-descricao-defeito',
		'form-diferenca-ok-ng',
		'form-resultado-aba',
	].forEach(clearFieldError);

	[
		'form-group-onde-encontrado',
		'form-group-origem-suspeita',
		'form-group-teste-aba',
		'form-group-contencao',
		'form-group-reparo',
	].forEach(clearRadioGroupError);
}

function showValidationSummary(message){
	const box = document.getElementById('form-validation-summary');
	const text = document.getElementById('form-validation-text');
	if (!box || !text) return;
	text.textContent = message;
	box.classList.remove('hidden');
}

function clearValidationSummary(){
	const box = document.getElementById('form-validation-summary');
	if (!box) return;
	box.classList.add('hidden');
}

function openDetectionReview(data){
	const modal = document.getElementById('id-detection-review-modal');
	if (!modal || !data?.top_match) return Promise.resolve(true);
	const top = data.top_match;
	const setText = (id, value) => {
		const element = document.getElementById(id);
		if (element) element.textContent = String(value || '—');
	};
	setText('id-detection-review-score', `${Number(top.score || 0)}%`);
	setText('id-detection-review-bqr', top.bqr || 'Ocorrência histórica');
	setText('id-detection-review-source', top.source || 'Histórico QAPP');
	setText(
		'id-detection-review-title',
		[top.part_number, top.part_name].filter(Boolean).join(' · ') || 'Ocorrência histórica'
	);
	setText('id-detection-review-explanation', data.explanation || 'Foram encontrados sinais semelhantes no histórico.');
	setText(
		'id-detection-review-action',
		top.acoes_definitivas || top.acoes_contencao || 'Nenhuma ação anterior foi registrada.'
	);
	const signals = document.getElementById('id-detection-review-signals');
	if (signals) {
		signals.replaceChildren();
		(top.reasons || []).slice(0, 6).forEach((reason) => {
			const badge = document.createElement('span');
			badge.className = 'badge badge-outline badge-sm';
			badge.textContent = reason;
			signals.appendChild(badge);
		});
	}

	return new Promise((resolve) => {
		const continueButton = document.getElementById('id-detection-review-continue');
		const cancelButton = document.getElementById('id-detection-review-cancel');
		const closeButton = document.getElementById('id-detection-review-close');
		const backdropButton = document.getElementById('id-detection-review-backdrop');
		let settled = false;
		const finish = (proceed) => {
			if (settled) return;
			settled = true;
			continueButton?.removeEventListener('click', onContinue);
			cancelButton?.removeEventListener('click', onCancel);
			closeButton?.removeEventListener('click', onCancel);
			backdropButton?.removeEventListener('click', onCancel);
			modal.removeEventListener('cancel', onDialogCancel);
			if (modal.open) modal.close();
			resolve(proceed);
		};
		const onContinue = () => finish(true);
		const onCancel = () => finish(false);
		const onDialogCancel = (event) => {
			event.preventDefault();
			finish(false);
		};
		continueButton?.addEventListener('click', onContinue);
		cancelButton?.addEventListener('click', onCancel);
		closeButton?.addEventListener('click', onCancel);
		backdropButton?.addEventListener('click', onCancel);
		modal.addEventListener('cancel', onDialogCancel);
		if (typeof modal.showModal === 'function') modal.showModal();
		else modal.classList.add('modal-open');
	});
}

async function reviewDetectionBeforeSubmit(payload){
	if (!ID_DETECTION_ANALYZE_URL || !payload || !payload.part_number) return true;
	try {
		const response = await fetch(ID_DETECTION_ANALYZE_URL, {
			method: 'POST',
			credentials: 'same-origin',
			headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
			body: JSON.stringify({
				part_number: payload.part_number,
				filters: { source: 'all' },
			}),
		});
		const data = await response.json().catch(() => ({}));
		if (!response.ok || !data.ok) throw new Error(data.error || 'Falha na análise preventiva.');
		if (!data.top_match) return true;
		return openDetectionReview(data);
	} catch (error) {
		console.warn('Preventive detection unavailable:', error);
		notify('warning', 'O Motor de Detecção não respondeu. O lançamento seguirá normalmente.');
		return true;
	}
}

function bindSubmit(){
	const btn = document.getElementById('submit-form');
	if(!btn) return;
	// Prevent multiple bindings and rapid double submissions
	if (btn.dataset.bound === '1') return;
	btn.dataset.bound = '1';
	let submitting = false;
	btn.addEventListener('click', async () => {
		if (submitting) return;
		const isSubparte = String(window.__flowType || '') === 'sub_parte';
		const getRadioVal = (name) => {
			const sel = document.querySelector(`input[name="${name}"]:checked`);
			return sel ? sel.value : '';
		};
		const payload = isSubparte
			? {
				data: document.getElementById('form-data')?.value || '',
				colaborador: document.getElementById('form-colaborador')?.value || '',
				marca: document.getElementById('form-marca')?.value || '',
				brand_code: getBrandIdPrefix(document.getElementById('form-marca')?.value || ''),
				modelo: document.getElementById('form-modelo')?.value || '',
				part_number: document.getElementById('form-part-number')?.value || '',
				part_name: document.getElementById('form-part-name')?.value || '',
				sub_number: document.getElementById('form-sub-number')?.value || '',
				sub_name: document.getElementById('form-sub-name')?.value || '',
				qtd_subparte: document.getElementById('form-subparte-qtd')?.value || '',
				lote: document.getElementById('form-subparte-lote')?.value || '',
				motivo: document.getElementById('form-subparte-motivo')?.value || '',
				tipo_id: 'SUBPARTE',
			}
			: {
				data: document.getElementById('form-data')?.value || '',
				colaborador: document.getElementById('form-colaborador')?.value || '',
				marca: document.getElementById('form-marca')?.value || '',
				brand_code: getBrandIdPrefix(document.getElementById('form-marca')?.value || ''),
				modelo: document.getElementById('form-modelo')?.value || '',
				part_number: document.getElementById('form-part-number')?.value || '',
				part_name: document.getElementById('form-part-name')?.value || '',
				qtde: document.getElementById('form-qtd')?.value || '',
				lote: document.getElementById('form-lote')?.value || '',
				lote_case: document.getElementById('form-case')?.value || '',
				predio: document.getElementById('form-onde-encontrou')?.value || '',
				local_problema: getRadioVal('onde_encontrado'),
				origem: getRadioVal('origem_suspeita'),
				grupo_falha: document.getElementById('form-grupo-falha')?.value || '',
				modo_falha: document.getElementById('form-modo-falha')?.value || '',
				descricao_problema: document.getElementById('form-descricao-defeito')?.value || '',
				diferenca_okng: document.getElementById('form-diferenca-ok-ng')?.value || '',
				teste_aba: (getRadioVal('teste_aba') === 'sim' ? 'SIM' : (getRadioVal('teste_aba') === 'nao' ? 'NAO' : '')),
				resultado_aba: document.getElementById('form-resultado-aba')?.value || '',
				contencao: getRadioVal('contencao'),
				reparo: getRadioVal('reparo'),
				tipo_id: (function(){
					// Derive from selected flow and nacional state
					const sp = window.__selectedPeca;
					if (sp && sp.isNacional) return 'REPOSIÇÃO';
					const ft = window.__flowType;
					return (ft === 'melhoria') ? 'MELHORIA' : 'REPOSIÇÃO';
				})()
			};

		const validation = isSubparte ? validateSubparteForm(payload) : validateIdForm(payload);
		if(!validation.ok){
			notify('error', 'Existem campos obrigatórios pendentes.');
			const firstInvalid = document.querySelector('.input-error, .select-error, .textarea-error, .outline-error');
			if (firstInvalid && typeof firstInvalid.scrollIntoView === 'function') {
				firstInvalid.scrollIntoView({ behavior: 'smooth', block: 'center' });
			}
			return;
		}

		const submitUrl = isSubparte ? ID_SUBPARTES_SUBMIT_URL : ID_SUBMIT_URL;

		submitting = true;
		btn.disabled = true;

		try{
			if (!isSubparte) {
				const originalLabel = btn.textContent;
				btn.textContent = 'Analisando histórico...';
				const proceed = await reviewDetectionBeforeSubmit(payload);
				btn.textContent = originalLabel;
				if (!proceed) return;
			}
			const res = await fetch(submitUrl, {
				method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload)
			});
			const json = await res.json();
			console.debug('ID submit payload:', payload);
			console.debug('ID submit response:', json);
			if(json.ok){
				completionState.bqr = json.bqr || '';
				completionState.tipoId = payload.tipo_id || '';
				completionState.recordId = Number(json.record_id || json.recordId || 0);
				completionState.folder = '';
				completionState.pendingEvidence = true;
				completionState.uploadCompleted = false;
				window.__lastGeneratedId = {
					bqr: json.bqr || '',
					tipo_id: payload.tipo_id || '',
					record_id: Number(json.record_id || json.recordId || 0),
					folder: ''
				};

				const modal = document.getElementById('review-modal');
				const content = document.getElementById('review-content');
				if (modal && content){

						const contencaoMap = {
							'pontual_sem_acao': 'A falha foi pontual, e nenhuma ação extra foi realizada no processo',
							'acoes_tomadas_inspecao_contem': 'Ações foram tomadas, peças extras inspecionadas e/ou adicionado contenção',
							'tentativa_reparo_sem_sucesso': 'Houve tentativa de reparo, porém sem sucesso.'
						};
						const reparoMap = {
							'nao_sem_possibilidade': 'Não, sem possibilidade de reparo.',
							'sim_porem_sem_sucesso': 'Sim, porém sem sucesso.'
						};
						const ondeMap = {
							'na_embalagem': 'Na Embalagem',
							'no_processo': 'No Processo',
							'durante_inspecao': 'Durante a Inspeção'
						};
						const origemMap = {
							'processo_fornecedor': 'Falha do processo do Fornecedor',
							'proveniente_embalagem': 'Falha proveniente da Embalagem'
						};
					const lines = isSubparte
						? [
							['BQR', json.bqr],
							['Data', payload.data],
							['Colaborador', payload.colaborador],
							['Marca', payload.marca],
							['Modelo', payload.modelo],
							['Part Number', payload.part_number],
							['Part Name', payload.part_name],
							['Sub Number', payload.sub_number],
							['Sub Name', payload.sub_name],
							['Qtd_Subparte', payload.qtd_subparte],
							['Lote', payload.lote],
							['Motivo', payload.motivo],
						]
						: [
							['BQR', json.bqr],
							['Data', payload.data],
							['Colaborador', payload.colaborador],
							['Marca', payload.marca],
							['Versão', payload.modelo],
							['Part Number', payload.part_number],
							['Part Name', payload.part_name],
							['Qtde', payload.qtde],
							['Lote', payload.lote],
							['Nº Case', payload.lote_case],
							['Prédio', payload.predio],
							['Onde encontrado', ondeMap[payload.local_problema] || payload.local_problema],
							['Origem suspeita', origemMap[payload.origem] || payload.origem],
							['Grupo de falha', payload.grupo_falha],
							['Modo de falha', payload.modo_falha],
							['Descrição', payload.descricao_problema],
							['Diferença OK/NG', payload.diferenca_okng],
							['Teste ABA', payload.teste_aba],
							['Resultado ABA', payload.resultado_aba],
							['Contenção', contencaoMap[payload.contencao] || payload.contencao],
							['Reparo', reparoMap[payload.reparo] || payload.reparo],
						];
					content.innerHTML = '';
					const grid = document.createElement('div');
					grid.className = 'grid grid-cols-1 md:grid-cols-2 gap-2';
						'form-bqri-area',
					lines.forEach(([label, value]) => {
						const item = document.createElement('div');
						const strong = document.createElement('strong');
						strong.textContent = `${label}: `;
						const span = document.createElement('span');
						span.textContent = value || '—';
						item.appendChild(strong);
						item.appendChild(span);
						grid.appendChild(item);
					});
					content.appendChild(grid);
					if (typeof modal.showModal === 'function'){
						modal.showModal();
						modal.classList.add('modal-open');
					}
				}

				notify('success', `Salvo com sucesso: ${json.bqr}`);

				resetFormValues({ keepReview: true });
			}else{
				notify('error', json.error || 'Falha ao enviar');
			}
			}catch(e){
			console.error('ID submit error:', e);
			notify('error', 'Erro ao enviar');
			} finally {
				submitting = false;
				btn.disabled = false;
			}
	});
}

function notify(kind, message){
	if (typeof window.showToast === 'function'){
		window.showToast(kind, message);
		return;
	}
	const toast = document.getElementById('toast-container');
	if (!toast) return;
	toast.innerHTML = '';
	const alert = document.createElement('div');
	alert.className = `alert ${kind === 'error' ? 'alert-error' : kind === 'warning' ? 'alert-warning' : 'alert-success'}`;
	const span = document.createElement('span');
	span.textContent = String(message || '');
	alert.appendChild(span);
	toast.appendChild(alert);
	toast.classList.remove('hidden');
	setTimeout(()=>{ toast.classList.add('hidden'); }, 3000);
}

function resetFormValues(opts){
	clearValidationSummary();
	clearAllValidationErrors();
	['form-qtd','form-lote','form-case','form-descricao-defeito','form-diferenca-ok-ng','form-resultado-aba'].forEach(id=>{
		const el = document.getElementById(id);
		if (el) el.value = '';
	});
	['form-subparte-qtd','form-subparte-lote','form-subparte-motivo','form-sub-number','form-sub-name'].forEach(id=>{
		const el = document.getElementById(id);
		if (el) el.value = '';
	});

	const gf = document.getElementById('form-grupo-falha');
	const mf = document.getElementById('form-modo-falha');
	if (gf) gf.selectedIndex = 0;
	if (mf){
		mf.disabled = true;
		mf.innerHTML = '';
		const opt = document.createElement('option');
		opt.disabled = true; opt.selected = true; opt.textContent = 'Selecione um grupo primeiro';
		mf.appendChild(opt);
	}

	['onde_encontrado','origem_suspeita','teste_aba','contencao','reparo'].forEach(name=>{
		document.querySelectorAll(`input[name="${name}"]`).forEach(r=>{ r.checked = false; });
	});

	const abaWrapper = document.getElementById('aba-resultado-wrapper');
	abaWrapper?.classList.add('hidden');
	document.getElementById('form-subparte-selected')?.classList.add('hidden');
	document.getElementById('form-subparte-section')?.classList.add('hidden');
	document.getElementById('form-details-section')?.classList.remove('hidden');

}

