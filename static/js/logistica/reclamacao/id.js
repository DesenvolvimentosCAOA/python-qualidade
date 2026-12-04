document.addEventListener('DOMContentLoaded', () => {
	const screens = ['log-screen-start', 'log-screen-marca', 'log-screen-carro', 'log-screen-versao', 'log-screen-peca', 'log-screen-form'];
	const stack = [];
	const itemsPerPage = 50;
	const pageConfig = document.getElementById('log-id-page-config');
	const submitUrl = pageConfig?.dataset.submitUrl || '/logistica/reclamacoes/id/submit';
	const evidenceCreateUrl = pageConfig?.dataset.evidenceCreateUrl || '/logistica/reclamacoes/id/evidencias/create-folder';
	const evidenceUploadUrl = pageConfig?.dataset.evidenceUploadUrl || '/logistica/reclamacoes/id/evidencias/upload';
	const processCatalogUrl = pageConfig?.dataset.processCatalogUrl || '/banco-dados/api/job-process-availability';
	window.__lastGeneratedLogId = window.__lastGeneratedLogId || { bqr: '', tipo_id: '', folder: '' };
	const completionState = {
		bqr: '',
		tipoId: '',
		recordId: 0,
		folder: '',
		pendingEvidence: false,
		uploadCompleted: false,
	};
	let flowType = null;
	let selectedBrand = null;
	let selectedCar = null;
	let selectedVersion = null;
	let selectedJobTable = '';
	let selectedPeca = null;
	let allPecas = [];
	let currentPage = 1;
	let suppressReviewModalClose = false;
	let suppressEvidenceModalClose = false;

	const EVIDENCE_INPUT_CONFIG = [
		{ inputId: 'log-ev-pack-list', fieldName: 'pack_list_files', zoneId: 'log-ev-zone-pack-list', countId: 'log-ev-count-pack-list', previewId: 'log-ev-preview-pack-list', clearId: 'log-ev-clear-pack-list' },
		{ inputId: 'log-ev-embalagem', fieldName: 'embalagem_files', zoneId: 'log-ev-zone-embalagem', countId: 'log-ev-count-embalagem', previewId: 'log-ev-preview-embalagem', clearId: 'log-ev-clear-embalagem' },
		{ inputId: 'log-ev-evidencias', fieldName: 'evidencias_files', zoneId: 'log-ev-zone-evidencias', countId: 'log-ev-count-evidencias', previewId: 'log-ev-preview-evidencias', clearId: 'log-ev-clear-evidencias' },
	];
	const evidenceFilesState = Object.create(null);
	const evidencePreviewUrls = Object.create(null);
	const EVIDENCE_IMAGE_COMPRESSION = {
		maxDimension: 2200,
		jpegQuality: 0.78,
		minBytesForCompression: 350 * 1024,
	};
	const EVIDENCE_VIDEO_COMPRESSION = {
		maxDimension: 1280,
		videoBitsPerSecond: 1_200_000,
		audioBitsPerSecond: 96_000,
		minBytesForCompression: 2 * 1024 * 1024,
		maxDurationSeconds: 180,
		frameRate: 24,
	};

	const CAR_BY_BRAND = {
		chery: ['Tiggo 5', 'Tiggo 7', 'Tiggo 8'],
		changan: ['S202', 'C928', 'C655'],
		hyundai: ['HR', 'New Tucson'],
	};

	const CAR_IMAGE_MAP = {
		'Tiggo 5': 'tiggo5.png',
		'Tiggo 7': 'tiggo7.png',
		'Tiggo 8': 'tiggo8.png',
		'HR': 'HR.png',
		'New Tucson': 'tucson.png',
		'S202': 'S202.png',
		'C928': 'C928.png',
		'C655': 'C655.png',
	};

	const VERSIONS_BY_CAR = {
		'Tiggo 5': ['T19 ICE HC', 'T19 ICE LC', 'T19 48V ADAS', 'T19 FL2'],
		'Tiggo 7': ['T1E ICE LC', 'T1E ADAS', 'T1E 48V ADAS'],
		'Tiggo 8': ['T18 FL3'],
		'HR': ['DBLE', 'D984'],
		'New Tucson': ['FL PE'],
		'S202': ['S202 Comum', 'S202 LV2', 'S202 LV4'],
		'C928': ['C928 Comum', 'C928 LV2', 'C928 LV4'],
		'C655': ['C655 Comum', 'C655 LV2', 'C655 LV4'],
	};
	const JOB_TABLE_BY_SELECTION = new Map();
	const CAR_STATUS_BY_NAME = new Map();
	const VERSION_STATUS_BY_SELECTION = new Map();

	function jobSelectionKey(brand, car, version) {
		return [brand, car, version].map((value) => String(value || '').trim().toLowerCase()).join('|');
	}

	async function loadProcessAvailability() {
		try {
			const response = await fetch(processCatalogUrl, {headers: {'Accept': 'application/json'}});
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
			Object.entries({'log-marca-chery':'chery', 'log-marca-changan':'changan', 'log-marca-hyundai':'hyundai'}).forEach(([id, key]) => {
				document.getElementById(id)?.classList.toggle('hidden', !enabledBrands.has(key));
			});
		} catch (error) {
			console.warn('Não foi possível aplicar a disponibilidade dos jobs.', error);
		}
	}

	function notify(kind, message) {
		if (typeof window.showToast === 'function') {
			window.showToast(kind, message);
			return;
		}
		window.alert(String(message || ''));
	}

	function show(screenId) {
		screens.forEach((id) => {
			const element = document.getElementById(id);
			if (!element) return;
			element.classList.toggle('hidden', id !== screenId);
		});
		updateFlowSummary();
		updateStepProgress(screenId);
	}

	function advance(screenId) {
		stack.push(screenId);
		show(screenId);
		if (screenId === 'log-screen-form') {
			renderForm();
		}
	}

	function back() {
		stack.pop();
		show(stack[stack.length - 1] || 'log-screen-start');
	}

	function getCompletionFeedbackElements() {
		return {
			wrap: document.getElementById('log-id-finish-feedback'),
			card: document.getElementById('log-id-finish-feedback-card'),
			icon: document.getElementById('log-id-finish-feedback-icon'),
			title: document.getElementById('log-id-finish-feedback-title'),
			message: document.getElementById('log-id-finish-feedback-message'),
			detail: document.getElementById('log-id-finish-feedback-detail'),
			action: document.getElementById('log-id-finish-feedback-action'),
			dismiss: document.getElementById('log-id-finish-feedback-dismiss'),
		};
	}

	function hideCompletionFeedback() {
		const { wrap } = getCompletionFeedbackElements();
		if (wrap) wrap.classList.add('hidden');
	}

	function showCompletionFeedback(options = {}) {
		const { wrap, card, icon, title, message, detail, action } = getCompletionFeedbackElements();
		if (!wrap || !card || !icon || !title || !message || !detail || !action) return;
		const tone = options.tone || 'warning';
		wrap.classList.remove('hidden');
		card.className = `card rid-feedback shadow-sm ${tone === 'success' ? 'border border-success/40 bg-success/10' : 'border border-warning/40 bg-warning/10'}`;
		icon.textContent = '';
		icon.className = `bi rid-feedback-icon ${tone === 'success' ? 'bi-check-circle-fill text-success' : 'bi-exclamation-triangle-fill text-warning'}`;
		title.textContent = options.title || '';
		message.textContent = options.message || '';
		detail.textContent = options.detail || '';
		action.textContent = options.actionLabel || 'Retomar envio de evidências';
		action.dataset.action = options.action || '';
		action.classList.toggle('hidden', !options.action);
		window.requestAnimationFrame(() => {
			wrap.scrollIntoView({ block: 'start', behavior: 'smooth' });
		});
	}

	function hasPendingEvidence() {
		return !!(completionState.pendingEvidence && completionState.bqr);
	}

	function showPendingEvidenceFeedback() {
		if (!hasPendingEvidence()) return;
		const actionLabel = completionState.folder ? 'Retomar envio de evidências' : 'Criar pasta e subir evidências';
		showCompletionFeedback({
			tone: 'warning',
			title: 'ID salvo, mas as evidências ainda não foram enviadas',
			message: completionState.folder
				? 'Você fechou a janela de upload antes de concluir o envio. Retome o processo para anexar os arquivos deste ID.'
				: 'O ID foi salvo, mas a pasta e o envio de evidências ainda não foram concluídos.',
			detail: completionState.bqr ? `ID gerado: ${completionState.bqr}` : '',
			action: 'resume-evidence',
			actionLabel,
		});
	}

	function showSuccessfulCompletionFeedback(bqr, uploadCount, compressedImagesCount, compressedVideosCount) {
		const parts = [];
		if (bqr) parts.push(`ID: ${bqr}`);
		if (Number(uploadCount || 0) > 0) parts.push(`${uploadCount} arquivo(s) enviado(s)`);
		if (Number(compressedImagesCount || 0) > 0) parts.push(`${compressedImagesCount} imagem(ns) reduzida(s)`);
		if (Number(compressedVideosCount || 0) > 0) parts.push(`${compressedVideosCount} video(s) compactado(s)`);
		showCompletionFeedback({
			tone: 'success',
			title: 'ID finalizado com sucesso',
			message: 'Tudo correu certo. O ID foi salvo e as evidências foram enviadas para a pasta correta.',
			detail: parts.join(' • '),
		});
	}

	function goToStartScreen(options = {}) {
		const { resetCompletion = true } = options;
		flowType = null;
		selectedBrand = null;
		selectedCar = null;
		selectedVersion = null;
		selectedPeca = null;
		allPecas = [];
		currentPage = 1;
		clearEvidenceInputs();
		clearEvidenceStatus();
		if (resetCompletion) {
			resetCompletionState();
			hideCompletionFeedback();
		}
		stack.length = 0;
		stack.push('log-screen-start');
		show('log-screen-start');
		resetEditableFields();
	}

	function navigateToStart() {
		closeReviewModal(true);
		closeEvidenceModal(true);
		goToStartScreen();
	}

	function resetCompletionState() {
		completionState.bqr = '';
		completionState.tipoId = '';
		completionState.recordId = 0;
		completionState.folder = '';
		completionState.pendingEvidence = false;
		completionState.uploadCompleted = false;
		window.__lastGeneratedLogId = { bqr: '', tipo_id: '', folder: '', record_id: 0 };
	}

	function closeReviewModal(suppressHandler) {
		const modal = document.getElementById('log-review-modal');
		if (!modal) return;
		if (suppressHandler && modal.open) suppressReviewModalClose = true;
		try {
			if (typeof modal.close === 'function' && modal.open) {
				modal.close();
			}
		} catch (_) {}
		modal.classList.remove('modal-open');
	}

	function closeEvidenceModal(suppressHandler) {
		const modal = document.getElementById('log-evidence-modal');
		if (!modal) return;
		if (suppressHandler && modal.open) suppressEvidenceModalClose = true;
		try {
			if (typeof modal.close === 'function' && modal.open) {
				modal.close();
			}
		} catch (_) {}
		modal.classList.remove('modal-open');
	}

	function openReviewModal(payload, responseJson) {
		hideCompletionFeedback();
		const modal = document.getElementById('log-review-modal');
		const content = document.getElementById('log-review-content');
		if (!modal || !content) return;
		const flowLabel = flowType === 'melhoria' ? 'Melhoria de Peça' : 'Peça Inteira';
		const rows = [
			['ID', responseJson?.bqr || '—'],
			['Fluxo', flowLabel],
			['Marca', payload.marca],
			['Versão', payload.modelo],
			['Part Number', payload.part_number],
			['Part Name', payload.part_name],
			['Quantidade', payload.qtde],
			['Nº Lote', payload.lote],
			['Nº Case', payload.lote_case],
			['Grupo de Falha', payload.grupo_falha],
			['Tipo de problema', payload.modo_falha],
			['Onde encontrou', payload.predio],
			['Quando encontrou', payload.origem],
			['Descrição', payload.descricao_problema],
		];
		content.innerHTML = '';
		const grid = document.createElement('div');
		grid.className = 'grid grid-cols-1 md:grid-cols-2 gap-2';
		rows.forEach(([label, value]) => {
			const item = document.createElement('div');
			const strong = document.createElement('strong');
			strong.textContent = `${label}: `;
			const span = document.createElement('span');
			span.textContent = String(value || '—');
			item.appendChild(strong);
			item.appendChild(span);
			grid.appendChild(item);
		});
		content.appendChild(grid);
		if (typeof modal.showModal === 'function') {
			modal.showModal();
			modal.classList.add('modal-open');
		}
	}

	function updateEvidenceUploadProgress(percent, label) {
		const wrap = document.getElementById('log-evidence-upload-status');
		const text = document.getElementById('log-evidence-status-text');
		const value = document.getElementById('log-evidence-status-percent');
		const bar = document.getElementById('log-evidence-progress-bar');
		const safePercent = Math.max(0, Math.min(100, Number(percent || 0)));
		if (wrap) wrap.classList.remove('hidden');
		if (text) text.textContent = label || 'Preparando envio...';
		if (value) value.textContent = `${Math.round(safePercent)}%`;
		if (bar) bar.value = safePercent;
	}

	function clearEvidenceStatus() {
		const wrap = document.getElementById('log-evidence-upload-status');
		const text = document.getElementById('log-evidence-status-text');
		const value = document.getElementById('log-evidence-status-percent');
		const bar = document.getElementById('log-evidence-progress-bar');
		if (wrap) wrap.classList.add('hidden');
		if (text) text.textContent = 'Preparando envio...';
		if (value) value.textContent = '0%';
		if (bar) bar.value = 0;
	}

	function isDesktopDropEnabled() {
		try {
			return !!(window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches);
		} catch (_) {
			return false;
		}
	}

	function isAcceptedEvidenceFile(file) {
		return !!(file && /^(image|video)\//i.test(String(file.type || '')));
	}

	function canCompressEvidenceImage(file) {
		const type = String(file?.type || '').toLowerCase();
		return ['image/jpeg', 'image/jpg', 'image/png', 'image/webp'].includes(type);
	}

	function canCompressEvidenceVideo(file) {
		const type = String(file?.type || '').toLowerCase();
		return /^video\//i.test(type) &&
			typeof MediaRecorder !== 'undefined' &&
			typeof document?.createElement === 'function' &&
			typeof document.createElement('canvas')?.captureStream === 'function';
	}

	function getVideoCompressionMimeType() {
		if (typeof MediaRecorder === 'undefined' || typeof MediaRecorder.isTypeSupported !== 'function') return '';
		const candidates = [
			'video/webm;codecs=vp9,opus',
			'video/webm;codecs=vp8,opus',
			'video/webm',
		];
		for (const mimeType of candidates) {
			if (MediaRecorder.isTypeSupported(mimeType)) return mimeType;
		}
		return '';
	}

	function loadImageElement(file) {
		return new Promise((resolve, reject) => {
			const reader = new FileReader();
			reader.onerror = () => reject(new Error('Falha ao ler imagem para compressão.'));
			reader.onload = () => {
				const image = new Image();
				image.onload = () => resolve(image);
				image.onerror = () => reject(new Error('Falha ao carregar imagem para compressão.'));
				image.src = reader.result;
			};
			reader.readAsDataURL(file);
		});
	}

	function canvasToBlob(canvas, mimeType, quality) {
		return new Promise((resolve, reject) => {
			canvas.toBlob((blob) => {
				if (blob) resolve(blob);
				else reject(new Error('Falha ao converter imagem comprimida.'));
			}, mimeType, quality);
		});
	}

	function renameFileExtension(fileName, nextExtension) {
		const baseName = String(fileName || 'arquivo').replace(/\.[^.]+$/, '');
		return `${baseName}${nextExtension}`;
	}

	function waitForMediaEvent(target, eventName) {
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

	async function compressEvidenceImage(file) {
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
			const blob = await canvasToBlob(canvas, 'image/jpeg', EVIDENCE_IMAGE_COMPRESSION.jpegQuality);
			if (!blob || blob.size >= file.size * 0.95) return file;
			return new File([blob], renameFileExtension(file.name, '.jpg'), {
				type: 'image/jpeg',
				lastModified: Date.now(),
			});
		} catch (_) {
			return file;
		}
	}

	async function compressEvidenceVideo(file) {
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
				audioBitsPerSecond: EVIDENCE_VIDEO_COMPRESSION.audioBitsPerSecond,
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
				lastModified: Date.now(),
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

	function getEvidenceConfig(inputId) {
		return EVIDENCE_INPUT_CONFIG.find((item) => item.inputId === inputId) || null;
	}

	function removeEvidenceFile(inputId, index) {
		const files = Array.from(getEvidenceFiles(inputId));
		if (index < 0 || index >= files.length) return;
		files.splice(index, 1);
		evidenceFilesState[inputId] = files;
		syncEvidenceInputFiles(inputId);
		renderEvidenceFiles(inputId);
	}

	function openEvidenceFilePreview(file) {
		if (!file) return;
		const url = URL.createObjectURL(file);
		window.open(url, '_blank', 'noopener');
		window.setTimeout(() => {
			try { URL.revokeObjectURL(url); } catch (_) {}
		}, 60_000);
	}

	function getEvidenceFiles(inputId) {
		return Array.isArray(evidenceFilesState[inputId]) ? evidenceFilesState[inputId] : [];
	}

	function revokeEvidencePreviewUrls(inputId) {
		(evidencePreviewUrls[inputId] || []).forEach((url) => {
			try {
				URL.revokeObjectURL(url);
			} catch (_) {}
		});
		evidencePreviewUrls[inputId] = [];
	}

	function syncEvidenceInputFiles(inputId) {
		const input = document.getElementById(inputId);
		if (!input || typeof DataTransfer === 'undefined') return;
		const dataTransfer = new DataTransfer();
		getEvidenceFiles(inputId).forEach((file) => dataTransfer.items.add(file));
		input.files = dataTransfer.files;
	}

	function mergeEvidenceFiles(currentFiles, incomingFiles) {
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

	function renderEvidenceFiles(inputId) {
		const config = getEvidenceConfig(inputId);
		if (!config) return;
		const files = getEvidenceFiles(inputId);
		const countEl = document.getElementById(config.countId);
		const previewEl = document.getElementById(config.previewId);
		const clearBtn = document.getElementById(config.clearId);
		const zone = document.getElementById(config.zoneId);
		if (countEl) countEl.textContent = `${files.length} ${files.length === 1 ? 'item' : 'itens'}`;
		if (clearBtn) clearBtn.classList.toggle('hidden', files.length === 0);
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

	function setEvidenceFiles(inputId, incomingFiles, options = {}) {
		const { append = true } = options;
		const nextFiles = append ? mergeEvidenceFiles(getEvidenceFiles(inputId), incomingFiles) : mergeEvidenceFiles([], incomingFiles);
		evidenceFilesState[inputId] = nextFiles;
		syncEvidenceInputFiles(inputId);
		renderEvidenceFiles(inputId);
	}

	function clearEvidenceField(inputId) {
		evidenceFilesState[inputId] = [];
		syncEvidenceInputFiles(inputId);
		const config = getEvidenceConfig(inputId);
		const input = document.getElementById(inputId);
		if (input) input.value = '';
		if (config) renderEvidenceFiles(inputId);
	}

	function clearEvidenceInputs() {
		EVIDENCE_INPUT_CONFIG.forEach((config) => clearEvidenceField(config.inputId));
	}

	function initializeEvidenceUploadUi() {
		const desktopDropEnabled = isDesktopDropEnabled();
		EVIDENCE_INPUT_CONFIG.forEach((config) => {
			evidenceFilesState[config.inputId] = getEvidenceFiles(config.inputId);
			renderEvidenceFiles(config.inputId);
			const input = document.getElementById(config.inputId);
			const zone = document.getElementById(config.zoneId);
			const clearButton = document.getElementById(config.clearId);
			const clickArea = zone?.querySelector('.rounded-xl');
			input?.addEventListener('change', () => setEvidenceFiles(config.inputId, input.files, { append: true }));
			clickArea?.addEventListener('click', (event) => {
				if (event.target.closest('input, button, a, video')) return;
				input?.click();
			});
			clearButton?.addEventListener('click', () => clearEvidenceField(config.inputId));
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

	function openEvidenceModal(folderPath, bqr) {
		const modal = document.getElementById('log-evidence-modal');
		if (!modal) return;
		const idLabel = document.getElementById('log-evidence-id-label');
		const folderLabel = document.getElementById('log-evidence-folder-path');
		completionState.folder = folderPath || completionState.folder;
		hideCompletionFeedback();
		clearEvidenceStatus();
		clearEvidenceInputs();
		if (idLabel) idLabel.textContent = bqr || '-';
		if (folderLabel) folderLabel.textContent = folderPath || '-';
		if (typeof modal.showModal === 'function') {
			modal.showModal();
			modal.classList.add('modal-open');
		}
	}

	function openPreparedEvidenceFlow(folderPath, bqr) {
		const reviewModal = document.getElementById('log-review-modal');
		let opened = false;
		const openModal = () => {
			if (opened) return;
			opened = true;
			window.requestAnimationFrame(() => openEvidenceModal(folderPath, bqr));
		};
		if (reviewModal && reviewModal.open) {
			reviewModal.addEventListener('close', openModal, { once: true });
			closeReviewModal(true);
			window.setTimeout(openModal, 150);
			return;
		}
		openModal();
	}

	async function createEvidenceFolderAndOpenModal(triggerButton) {
		const bqr = String(completionState.bqr || window.__lastGeneratedLogId?.bqr || '').trim();
		const tipoId = String(completionState.tipoId || window.__lastGeneratedLogId?.tipo_id || '').trim();
		if (!bqr) {
			notify('warning', 'Nenhum ID gerado para criar a pasta de evidências.');
			return;
		}
		if (completionState.folder) {
			openPreparedEvidenceFlow(completionState.folder, bqr);
			return;
		}
		const button = triggerButton || null;
		if (button) button.disabled = true;
		try {
			const response = await fetch(evidenceCreateUrl, {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ bqr, tipo_id: tipoId }),
			});
			const json = await response.json().catch(() => ({ ok: false }));
			if (!response.ok || !json.ok) {
				throw new Error((json && json.error) || 'Falha ao criar a pasta de evidências.');
			}
			completionState.folder = json.folder || '';
			window.__lastGeneratedLogId = {
				bqr,
				tipo_id: tipoId,
				record_id: Number(completionState.recordId || 0),
				folder: completionState.folder,
			};
			notify('success', `${json.exists ? 'Pasta localizada' : 'Pasta criada'}: ${json.folder}`);
			openPreparedEvidenceFlow(json.folder, bqr);
		} catch (error) {
			notify('error', error && error.message ? error.message : 'Falha ao criar a pasta de evidências.');
		} finally {
			if (button) button.disabled = false;
		}
	}

	async function buildCompressedEvidencePayload() {
		const compressedByField = Object.create(null);
		const queue = EVIDENCE_INPUT_CONFIG.flatMap((config) => getEvidenceFiles(config.inputId).map((file) => ({ config, file })));
		const total = queue.length;
		let processed = 0;
		let compressedImagesCount = 0;
		let compressedVideosCount = 0;
		for (const item of queue) {
			updateEvidenceUploadProgress(total ? (processed / total) * 35 : 0, `Preparando arquivos (${processed}/${total})`);
			const isVideo = /^video\//i.test(String(item.file?.type || ''));
			let preparedFile = item.file;
			if (isVideo) {
				preparedFile = await compressEvidenceVideo(item.file);
				if (preparedFile !== item.file) compressedVideosCount += 1;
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

	function uploadEvidenceFormData(formData) {
		return new Promise((resolve, reject) => {
			const xhr = new XMLHttpRequest();
			xhr.open('POST', evidenceUploadUrl, true);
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
				reject(new Error((json && json.error) || 'Falha ao enviar evidências.'));
			});
			xhr.addEventListener('error', () => reject(new Error('Falha de rede durante o upload.')));
			xhr.addEventListener('abort', () => reject(new Error('Upload cancelado.')));
			xhr.send(formData);
		});
	}

	async function uploadEvidenceFiles() {
		const button = document.getElementById('log-evidence-submit');
		const bqr = String(completionState.bqr || window.__lastGeneratedLogId?.bqr || '').trim();
		const tipoId = String(completionState.tipoId || window.__lastGeneratedLogId?.tipo_id || '').trim();
		if (!bqr) {
			notify('warning', 'Nenhum ID disponível para upload de evidências.');
			return;
		}
		const total = EVIDENCE_INPUT_CONFIG.reduce((sum, config) => sum + (document.getElementById(config.inputId)?.files?.length || 0), 0);
		if (total === 0) {
			notify('warning', 'Selecione ao menos um arquivo para enviar.');
			return;
		}
		if (button) button.disabled = true;
		try {
			updateEvidenceUploadProgress(0, 'Preparando arquivos...');
			const prepared = await buildCompressedEvidencePayload();
			const formData = new FormData();
			formData.append('bqr', bqr);
			formData.append('tipo_id', tipoId);
			Object.entries(prepared.compressedByField).forEach(([fieldName, files]) => {
				files.forEach((file) => formData.append(fieldName, file));
			});
			const json = await uploadEvidenceFormData(formData);
			completionState.pendingEvidence = false;
			completionState.uploadCompleted = true;
			completionState.folder = json.folder || completionState.folder;
			const compressionParts = [];
			if (prepared.compressedImagesCount) compressionParts.push(`${prepared.compressedImagesCount} imagem(ns)`);
			if (prepared.compressedVideosCount) compressionParts.push(`${prepared.compressedVideosCount} video(s)`);
			notify('success', `${json.count || total} arquivo(s) enviado(s) com sucesso.${compressionParts.length ? ` ${compressionParts.join(' e ')} foi(ram) reduzido(s).` : ''}`);
			showSuccessfulCompletionFeedback(
				bqr,
				json.count || total,
				prepared.compressedImagesCount || 0,
				prepared.compressedVideosCount || 0,
			);
			suppressEvidenceModalClose = true;
			closeEvidenceModal(false);
			goToStartScreen({ resetCompletion: false });
		} catch (error) {
			updateEvidenceUploadProgress(0, 'Falha no envio.');
			notify('error', error && error.message ? error.message : 'Falha ao enviar evidências.');
		} finally {
			if (button) button.disabled = false;
		}
	}

	function handleReviewModalClosed() {
		if (suppressReviewModalClose) {
			suppressReviewModalClose = false;
			return;
		}
		if (hasPendingEvidence()) {
			showPendingEvidenceFeedback();
			goToStartScreen({ resetCompletion: false });
			return;
		}
		navigateToStart();
	}

	function handleEvidenceModalClosed() {
		if (suppressEvidenceModalClose) {
			suppressEvidenceModalClose = false;
			return;
		}
		clearEvidenceStatus();
		if (hasPendingEvidence()) {
			showPendingEvidenceFeedback();
			goToStartScreen({ resetCompletion: false });
			return;
		}
		navigateToStart();
	}

	function updateFlowSummary() {
		const summary = document.getElementById('log-flow-summary');
		const flow = flowType === 'melhoria' ? 'Melhoria de Peça' : flowType === 'peca_inteira' ? 'Peça Inteira' : '—';
		const brand = selectedBrand ? selectedBrand.charAt(0).toUpperCase() + selectedBrand.slice(1) : '—';
		const partNumber = selectedPeca?.part_number || selectedPeca?.['part_number'] || '—';
		if (summary) summary.classList.toggle('hidden', !flowType && !selectedBrand && !selectedCar && !selectedVersion && !selectedPeca);
		[
			['log-sum-flow', `Fluxo: ${flow}`],
			['log-sum-brand', `Marca: ${brand}`],
			['log-sum-car', `Carro: ${selectedCar || '—'}`],
			['log-sum-version', `Versão: ${getSelectedModelLabel() || '—'}`],
			['log-sum-part', `PN: ${partNumber}`],
		].forEach(([id, text]) => {
			const element = document.getElementById(id);
			if (element) element.textContent = text;
		});
	}

	function updateStepProgress(screenId) {
		const order = {
			'log-screen-start': 0,
			'log-screen-marca': 1,
			'log-screen-carro': 2,
			'log-screen-versao': 3,
			'log-screen-peca': 4,
			'log-screen-form': 5,
		};
		const progress = document.getElementById('log-flow-progress');
		if (progress) progress.classList.toggle('hidden', !flowType);
		Object.entries(order).forEach(([id, index]) => {
			const step = document.getElementById(id.replace('screen', 'step'));
			if (!step) return;
			step.classList.toggle('step-primary', index <= (order[screenId] ?? 0));
		});
	}

	function getCarImageSrc(name) {
		const fileName = CAR_IMAGE_MAP[name];
		return fileName ? `/static/img/cars/${fileName}` : '';
	}

	function getSelectedModelLabel() {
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

	function getJobTableName() {
		if (!selectedBrand) return '';
		const controlledTable = selectedJobTable || JOB_TABLE_BY_SELECTION.get(jobSelectionKey(selectedBrand, selectedCar, selectedVersion));
		if (controlledTable) return controlledTable;
		const toKey = (value) => String(value || '').toLowerCase().replace(/\s+/g, '_').replace(/\-+/g, '_').replace(/[()]/g, '').replace(/__+/g, '_');
		if (selectedBrand === 'chery') {
			const modelMap = { tiggo_5: 'tiggo5', tiggo_7: 'tiggo7', tiggo_8: 'tiggo8' };
			const versionMap = {
				t19_ice_hc: 'T19_ICE_HC',
				t19_ice_lc: 'T19_ICE_LC',
				t19_48v_adas: 'T19_48V_ADAS',
				t19_fl2: 'T19_FL2',
				t1e_ice_lc: 'T1E_ICE_LC',
				t1e_adas: 'T1E_ADAS',
				t1e_48v_adas: 'T1E_48V_ADAS',
				t18_fl3: 'T18_FL3',
			};
			const modelKey = modelMap[toKey(selectedCar)];
			const versionKey = versionMap[toKey(selectedVersion)];
			return modelKey && versionKey ? `job_chery_${modelKey}_${versionKey}` : '';
		}
		if (selectedBrand === 'hyundai') {
			const modelMap = { hr: 'hr', new_tucson: 'tucson' };
			const versionMap = { dble: 'HR_DBLE', d984: 'HR_D984', fl_pe: 'TL_FLPE' };
			const modelKey = modelMap[toKey(selectedCar)];
			const versionKey = versionMap[toKey(selectedVersion)];
			return modelKey && versionKey ? `job_hyundai_${modelKey}_${versionKey}` : '';
		}
		if (selectedBrand === 'changan') {
			const modelMap = { s202: 's202', c928: 'c928', c655: 'c655' };
			const versionMap = {
				comum: 'comum',
				lv2: 'lv2',
				lv4: 'lv4',
				s202_comum: 'comum',
				s202_lv2: 'lv2',
				s202_lv4: 'lv4',
				c928_comum: 'comum',
				c928_lv2: 'lv2',
				c928_lv4: 'lv4',
				c655_comum: 'comum',
				c655_lv2: 'lv2',
				c655_lv4: 'lv4',
			};
			const modelKey = modelMap[toKey(selectedCar)];
			const versionKey = versionMap[toKey(selectedVersion)];
			return modelKey && versionKey ? `job_changan_${modelKey}_${versionKey}` : '';
		}
		return '';
	}

	function renderCars() {
		const container = document.getElementById('log-list-carro');
		if (!container) return;
		container.innerHTML = '';
		const cars = CAR_BY_BRAND[selectedBrand] || [];
		if (!cars.length) {
			container.innerHTML = '<div class="alert">Nenhum carro disponível para a marca selecionada.</div>';
			return;
		}
		cars.forEach((name) => {
			const button = document.createElement('button');
			button.type = 'button';
			button.className = 'rid-tile';
			button.addEventListener('click', () => {
				selectedCar = name;
				selectedJobTable = '';
				renderVersions();
				advance('log-screen-versao');
			});
			const imageSrc = getCarImageSrc(name);
			const media = document.createElement('span');
			media.className = 'rid-tile-media';
			if (imageSrc) {
				const image = document.createElement('img');
				image.src = imageSrc;
				image.alt = '';
				image.loading = 'lazy';
				image.decoding = 'async';
				image.onerror = () => {
					image.remove();
					media.classList.add('is-empty');
				};
				media.appendChild(image);
			} else {
				media.classList.add('is-empty');
			}
			const fallback = document.createElement('i');
			fallback.className = 'bi bi-car-front rid-tile-fallback';
			fallback.setAttribute('aria-hidden', 'true');
			media.appendChild(fallback);
			button.appendChild(media);
			const label = document.createElement('span');
			label.className = 'rid-tile-label';
			label.textContent = name;
			button.appendChild(label);
			const carStatus = CAR_STATUS_BY_NAME.get(jobSelectionKey(selectedBrand, name, '')) || 'producao';
			if (window.QAPPJobStatus?.createBadge) button.appendChild(window.QAPPJobStatus.createBadge(carStatus));
			container.appendChild(button);
		});
	}

	function renderVersions() {
		const container = document.getElementById('log-list-versao');
		if (!container) return;
		container.innerHTML = '';
		const versions = VERSIONS_BY_CAR[selectedCar] || [];
		if (!versions.length) {
			container.innerHTML = '<div class="alert">Nenhuma versão disponível para o carro selecionado.</div>';
			return;
		}
		versions.forEach((version) => {
			const button = document.createElement('button');
			button.type = 'button';
			button.className = 'rid-version';
			button.textContent = version;
			const versionIcon = document.createElement('i');
			versionIcon.className = 'bi bi-layers';
			versionIcon.setAttribute('aria-hidden', 'true');
			button.prepend(versionIcon);
			const versionStatus = VERSION_STATUS_BY_SELECTION.get(jobSelectionKey(selectedBrand, selectedCar, version)) || 'producao';
			if (window.QAPPJobStatus?.createBadge) button.appendChild(window.QAPPJobStatus.createBadge(versionStatus));
			button.addEventListener('click', () => {
				selectedVersion = version;
				selectedJobTable = JOB_TABLE_BY_SELECTION.get(jobSelectionKey(selectedBrand, selectedCar, version)) || '';
				renderPecas();
				advance('log-screen-peca');
			});
			container.appendChild(button);
		});
	}

	function renderPaginationControls(totalItems) {
		const container = document.getElementById('log-pagination-peca');
		if (!container) return;
		container.innerHTML = '';
		const totalPages = Math.ceil(totalItems / itemsPerPage);
		if (totalPages <= 1) return;
		const wrapper = document.createElement('div');
		wrapper.className = 'join';

		const prevButton = document.createElement('button');
		prevButton.type = 'button';
		prevButton.className = 'join-item btn';
		prevButton.textContent = '«';
		prevButton.disabled = currentPage === 1;
		prevButton.addEventListener('click', () => {
			if (currentPage <= 1) return;
			currentPage -= 1;
			displayPecas();
		});
		wrapper.appendChild(prevButton);

		const selector = document.createElement('select');
		selector.className = 'join-item select select-bordered';
		for (let index = 1; index <= totalPages; index += 1) {
			const option = document.createElement('option');
			option.value = String(index);
			option.textContent = `Página ${index} de ${totalPages}`;
			option.selected = index === currentPage;
			selector.appendChild(option);
		}
		selector.addEventListener('change', (event) => {
			currentPage = Number(event.target.value || 1);
			displayPecas();
		});
		wrapper.appendChild(selector);

		const nextButton = document.createElement('button');
		nextButton.type = 'button';
		nextButton.className = 'join-item btn';
		nextButton.textContent = '»';
		nextButton.disabled = currentPage === totalPages;
		nextButton.addEventListener('click', () => {
			if (currentPage >= totalPages) return;
			currentPage += 1;
			displayPecas();
		});
		wrapper.appendChild(nextButton);
		container.appendChild(wrapper);
	}

	function displayPecas() {
		const container = document.getElementById('log-list-peca');
		const searchInput = document.getElementById('log-search-peca');
		if (!container || !searchInput) return;
		const searchTerm = String(searchInput.value || '').toLowerCase().trim();
		const filteredPecas = allPecas.filter((row) => {
			const pn = String(row.part_number || row['part_number'] || '').toLowerCase();
			const name = String(row.part_name || row.part_name_eng || '').toLowerCase();
			return pn.includes(searchTerm) || name.includes(searchTerm);
		});

		container.innerHTML = '';
		const resultCount = document.getElementById('log-result-count-peca');
		if (resultCount) resultCount.textContent = filteredPecas.length ? `${filteredPecas.length} peça(s)` : '';
		const startIndex = (currentPage - 1) * itemsPerPage;
		const currentItems = filteredPecas.slice(startIndex, startIndex + itemsPerPage);
		if (!currentItems.length) {
			container.innerHTML = '<div class="alert">Nenhuma peça encontrada com o termo pesquisado.</div>';
			renderPaginationControls(0);
			return;
		}

		const brandName = selectedBrand ? selectedBrand.charAt(0).toUpperCase() + selectedBrand.slice(1) : '—';
		currentItems.forEach((row) => {
			const partNumber = row.part_number || row['part_number'] || '—';
			const partName = row.part_name || row.part_name_eng || '—';
			let imageUrl = row.imagem_url;
			if (typeof imageUrl === 'string') imageUrl = imageUrl.trim();
			if (!imageUrl || imageUrl === '-' || imageUrl === '—') imageUrl = '';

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
			if (imageUrl) {
				const photo = document.createElement('img');
				photo.src = imageUrl.startsWith('http') ? imageUrl : `/${imageUrl}`;
				photo.alt = partName;
				photo.loading = 'lazy';
				photo.decoding = 'async';
				photo.onerror = showNoPhoto;
				thumb.appendChild(photo);
			} else {
				showNoPhoto();
			}
			const info = document.createElement('div');
			info.className = 'rid-part-info';
			[['rid-part-pn', partNumber], ['rid-part-name', partName]].forEach(([className, value]) => {
				const line = document.createElement('div');
				line.className = className;
				line.title = value;
				line.textContent = value;
				info.appendChild(line);
			});
			const meta = document.createElement('div');
			meta.className = `rid-part-meta${row.isNacional ? ' is-nacional' : ''}`;
			meta.textContent = `${row.isNacional ? 'NACIONAL' : brandName} • ${selectedCar || '—'}`;
			info.appendChild(meta);
			const choose = document.createElement('button');
			choose.type = 'button';
			choose.className = 'btn btn-primary btn-sm js-log-select-part';
			choose.textContent = 'Selecionar';
			choose.addEventListener('click', () => {
				selectedPeca = row;
				advance('log-screen-form');
			});
			card.append(thumb, info, choose);
			container.appendChild(card);
		});

		renderPaginationControls(filteredPecas.length);
	}

	function renderForm() {
		if (!selectedPeca) return;
		const formattedDate = new Date().toLocaleDateString('pt-BR');
		const brandDisplay = selectedPeca.isNacional ? 'NACIONAL' : (selectedBrand ? selectedBrand.charAt(0).toUpperCase() + selectedBrand.slice(1) : '');
		[
			['log-form-data', formattedDate],
			['log-form-marca', brandDisplay],
			['log-form-modelo', getSelectedModelLabel() || ''],
			['log-form-part-number', selectedPeca.part_number || selectedPeca['part_number'] || '—'],
			['log-form-part-name', selectedPeca.part_name || selectedPeca.part_name_eng || '—'],
		].forEach(([id, value]) => {
			const element = document.getElementById(id);
			if (element) element.value = value;
		});
		updateFlowSummary();
	}

	function renderPecas() {
		const container = document.getElementById('log-list-peca');
		if (!container) return;
		container.innerHTML = '<span class="loading loading-spinner"></span>';
		const loadingCount = document.getElementById('log-result-count-peca');
		if (loadingCount) loadingCount.textContent = '';
		allPecas = [];
		currentPage = 1;
		const searchInput = document.getElementById('log-search-peca');
		if (searchInput) searchInput.value = '';

		const tableName = getJobTableName();
		if (!tableName) {
			container.innerHTML = '<div class="alert alert-error">Não foi possível determinar a tabela do JOB para esta seleção.</div>';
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
		const compactSelectionKey = (value) => normalizeSelectionKey(value).replace(/_/g, '');
		const selectedCarKey = normalizeSelectionKey(selectedCar);
		const selectedCarCompactKey = compactSelectionKey(selectedCar);
		const selectedVersionKeys = new Set(
			[selectedVersion, getSelectedModelLabel()]
				.map(normalizeSelectionKey)
				.filter(Boolean)
		);
		const selectedVersionCompactKeys = new Set(
			[selectedVersion, getSelectedModelLabel()]
				.map(compactSelectionKey)
				.filter(Boolean)
		);
		const ncMatchesSelection = (item) => {
			const rowCarKey = normalizeSelectionKey(item.carro || item.modelo || '');
			const rowCarCompactKey = compactSelectionKey(item.carro || item.modelo || '');
			if (
				rowCarKey
				&& selectedCarKey
				&& rowCarKey !== selectedCarKey
				&& rowCarCompactKey !== selectedCarCompactKey
			) return false;
			const rowVersionKey = normalizeSelectionKey(item.versao || '');
			const rowVersionCompactKey = compactSelectionKey(item.versao || '');
			if (
				rowVersionKey
				&& selectedVersionKeys.size
				&& !selectedVersionKeys.has(rowVersionKey)
				&& !selectedVersionCompactKeys.has(rowVersionCompactKey)
			) return false;
			return true;
		};

		const fetchRows = (tbl) => fetch(`/banco-dados/api/tabela/${encodeURIComponent(tbl)}/rows?limit=0`)
			.then((response) => {
				if (!response.ok) throw new Error(`Erro HTTP ${response.status}`);
				return response.json();
			})
			.then((payload) => ({ table: tbl, items: Array.isArray(payload.items) ? payload.items : [] }));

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

				if (!items.length) {
					container.innerHTML = '<div class="alert">Nenhuma peça disponível para a versão selecionada.</div>';
					return null;
				}
				const partNumbers = items.map((item) => item.part_number || item['part_number']).filter(Boolean);
				if (!partNumbers.length) {
					allPecas = items.map((item) => ({ ...item, isNacional: false }));
					displayPecas();
					return null;
				}
				return fetch('/banco-dados/api/check-nacionais', {
					method: 'POST',
					headers: { 'Content-Type': 'application/json' },
					body: JSON.stringify({ part_numbers: partNumbers }),
				})
					.then((response) => response.json())
					.then((nacionalPayload) => {
						// O servidor devolve o PN normalizado (sem espaços, maiúsculo); vale para JOB e peças não cadastradas.
						const nacionais = new Set((nacionalPayload.nacionais || []).map((pn) => String(pn || '').trim().toUpperCase()));
						allPecas = items.map((item) => ({
							...item,
							isNacional: nacionais.has(String(item.part_number || item['part_number'] || '').trim().toUpperCase()),
						}));
						displayPecas();
					});
			})
			.catch((error) => {
				container.innerHTML = `<div class="alert alert-error">Falha ao carregar peças: ${error && error.message ? error.message : String(error)}</div>`;
			});
	}

	function getRadioValue(name) {
		const checked = document.querySelector(`input[name="${name}"]:checked`);
		return checked ? String(checked.value || '').trim() : '';
	}

	function clearValidation() {
		const summary = document.getElementById('log-form-validation-summary');
		if (summary) summary.classList.add('hidden');
	}

	function showValidation(message) {
		const summary = document.getElementById('log-form-validation-summary');
		const text = document.getElementById('log-form-validation-text');
		if (summary) summary.classList.remove('hidden');
		if (text) text.textContent = message;
	}

	function resetEditableFields() {
		[
			'log-form-qtd',
			'log-form-lote',
			'log-form-case',
			'log-form-modo-falha',
			'log-form-predio',
			'log-form-descricao-problema',
		].forEach((id) => {
			const element = document.getElementById(id);
			if (!element) return;
			if ('value' in element) element.value = '';
		});
		document.querySelectorAll('input[name="log_origem"]').forEach((input) => {
			input.checked = false;
		});
		document.querySelectorAll('input[name="log_grupo_falha"]').forEach((input) => {
			input.checked = false;
		});
		clearValidation();
	}

	function buildPayload() {
		return {
			data: document.getElementById('log-form-data')?.value || '',
			tipo_id: flowType === 'melhoria' ? 'MELHORIA' : 'REPOSIÇÃO',
			marca: document.getElementById('log-form-marca')?.value || '',
			modelo: getSelectedModelLabel() || document.getElementById('log-form-modelo')?.value || '',
			part_number: document.getElementById('log-form-part-number')?.value || '',
			part_name: document.getElementById('log-form-part-name')?.value || '',
			qtde: document.getElementById('log-form-qtd')?.value || '',
			lote: document.getElementById('log-form-lote')?.value || '',
			lote_case: document.getElementById('log-form-case')?.value || '',
			origem: getRadioValue('log_origem'),
			grupo_falha: getRadioValue('log_grupo_falha'),
			modo_falha: document.getElementById('log-form-modo-falha')?.value || '',
			predio: document.getElementById('log-form-predio')?.value || '',
			local_problema: '',
			descricao_problema: document.getElementById('log-form-descricao-problema')?.value || '',
		};
	}

	function validatePayload(payload) {
		if (!selectedPeca) {
			showValidation('Selecione uma peça antes de salvar.');
			return false;
		}
		if (!payload.qtde || Number(payload.qtde) <= 0) {
			showValidation('Quantidade obrigatória e maior que zero.');
			return false;
		}
		if (!String(payload.lote || '').trim()) {
			showValidation('Nº Lote é obrigatório.');
			return false;
		}
		if (!String(payload.grupo_falha || '').trim()) {
			showValidation('Selecione o Grupo de Falha.');
			return false;
		}
		if (!String(payload.modo_falha || '').trim()) {
			showValidation('Selecione o tipo de problema.');
			return false;
		}
		if (!String(payload.predio || '').trim()) {
			showValidation('Selecione onde encontrou.');
			return false;
		}
		if (!String(payload.origem || '').trim()) {
			showValidation('Selecione quando encontrou.');
			return false;
		}
		if (!String(payload.descricao_problema || '').trim()) {
			showValidation('Descrição do problema é obrigatória.');
			return false;
		}
		clearValidation();
		return true;
	}

	async function saveForm() {
		const saveButton = document.getElementById('log-form-save');
		const payload = buildPayload();
		if (!validatePayload(payload)) return;
		if (saveButton) saveButton.disabled = true;
		try {
			const response = await fetch(submitUrl, {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify(payload),
			});
			const json = await response.json().catch(() => ({ ok: false }));
			if (!response.ok || !json.ok) {
				throw new Error((json && json.error) || 'Falha ao salvar o ID de Logística.');
			}
			completionState.bqr = String(json.bqr || '').trim();
			completionState.tipoId = String(payload.tipo_id || '').trim();
			completionState.recordId = Number(json.record_id || 0);
			completionState.folder = '';
			completionState.pendingEvidence = true;
			completionState.uploadCompleted = false;
			window.__lastGeneratedLogId = {
				bqr: completionState.bqr,
				tipo_id: completionState.tipoId,
				record_id: completionState.recordId,
				folder: '',
			};
			openReviewModal(payload, json);
			notify('success', `ID salvo com sucesso: ${json.bqr || 'LQRC/LQRI'}.`);
		} catch (error) {
			notify('error', error && error.message ? error.message : 'Falha ao salvar o ID de Logística.');
		} finally {
			if (saveButton) saveButton.disabled = false;
		}
	}

	function startFlow(nextFlowType) {
		hideCompletionFeedback();
		resetCompletionState();
		flowType = nextFlowType;
		stack.length = 0;
		stack.push('log-screen-marca');
		show('log-screen-marca');
	}

	document.getElementById('log-btn-peca-inteira')?.addEventListener('click', () => startFlow('peca_inteira'));
	document.getElementById('log-btn-melhoria-peca')?.addEventListener('click', () => startFlow('melhoria'));
	document.getElementById('log-btn-sub-parte')?.addEventListener('click', () => {
		window.location.href = '/avisos/maintenance';
	});

	const brandMap = {
		'log-marca-chery': 'chery',
		'log-marca-changan': 'changan',
		'log-marca-hyundai': 'hyundai',
	};
	Object.entries(brandMap).forEach(([id, brand]) => {
		document.getElementById(id)?.addEventListener('click', () => {
			selectedBrand = brand;
			selectedCar = null;
			selectedVersion = null;
			selectedJobTable = '';
			selectedPeca = null;
			renderCars();
			advance('log-screen-carro');
		});
	});

	document.querySelectorAll('.js-log-brand-img').forEach((image) => {
		image.addEventListener('error', () => image.classList.add('hidden'));
		if (image.complete && !image.naturalWidth) image.classList.add('hidden');
	});

	document.getElementById('log-search-peca')?.addEventListener('input', () => {
		currentPage = 1;
		displayPecas();
	});

	['log-form-qtd', 'log-form-lote', 'log-form-case', 'log-form-modo-falha', 'log-form-predio', 'log-form-descricao-problema'].forEach((id) => {
		document.getElementById(id)?.addEventListener('input', clearValidation);
		document.getElementById(id)?.addEventListener('change', clearValidation);
	});
	document.querySelectorAll('input[name="log_origem"]').forEach((input) => {
		input.addEventListener('change', clearValidation);
	});

	document.getElementById('log-form-save')?.addEventListener('click', saveForm);
	document.getElementById('log-review-back')?.addEventListener('click', () => {
		suppressReviewModalClose = true;
		closeReviewModal(false);
		navigateToStart();
	});
	document.getElementById('log-review-upload')?.addEventListener('click', (event) => {
		event.preventDefault();
		event.stopPropagation();
		createEvidenceFolderAndOpenModal(document.getElementById('log-review-upload'));
	});
	document.getElementById('log-id-finish-feedback-action')?.addEventListener('click', (event) => {
		event.preventDefault();
		event.stopPropagation();
		if (!hasPendingEvidence()) return;
		if (completionState.folder) {
			openPreparedEvidenceFlow(completionState.folder, completionState.bqr);
			return;
		}
		createEvidenceFolderAndOpenModal(document.getElementById('log-id-finish-feedback-action'));
	});
	document.getElementById('log-id-finish-feedback-dismiss')?.addEventListener('click', hideCompletionFeedback);
	document.getElementById('log-evidence-submit')?.addEventListener('click', uploadEvidenceFiles);
	document.getElementById('log-back-marca')?.addEventListener('click', navigateToStart);
	document.getElementById('log-back-carro')?.addEventListener('click', back);
	document.getElementById('log-back-versao')?.addEventListener('click', back);
	document.getElementById('log-back-peca')?.addEventListener('click', back);
	document.getElementById('log-back-form')?.addEventListener('click', back);
	document.getElementById('log-review-modal')?.addEventListener('close', handleReviewModalClosed);
	document.getElementById('log-evidence-modal')?.addEventListener('close', handleEvidenceModalClosed);
	initializeEvidenceUploadUi();
	loadProcessAvailability();

	goToStartScreen();
});
