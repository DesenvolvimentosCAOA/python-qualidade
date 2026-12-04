document.addEventListener('DOMContentLoaded', () => {
	const root = document.getElementById('sqe-enviadas-root');
	if (!root) return;

	const listUrl = root.dataset.listUrl || '';
	const detailUrlTemplate = root.dataset.detailUrlTemplate || '';
	const createFolderUrlTemplate = root.dataset.createFolderUrlTemplate || '';
	const uploadEvidenceUrlTemplate = root.dataset.uploadEvidenceUrlTemplate || '';
	const downloadEvidenceZipUrlTemplate = root.dataset.downloadEvidenceZipUrlTemplate || '';
	const updateFieldUrlTemplate = root.dataset.updateFieldUrlTemplate || '';
	const uploadPendingUrlTemplate = root.dataset.uploadPendingUrlTemplate || '';
	const tbody = document.getElementById('enviadas-tbody');
	const summary = document.getElementById('enviadas-summary');
	const searchInput = document.getElementById('enviadas-search');
	const tipoFilter = document.getElementById('enviadas-filter-tipo');
	const marcaFilter = document.getElementById('enviadas-filter-marca');
	const dataFilter = document.getElementById('enviadas-filter-data');
	const perPageSelect = document.getElementById('enviadas-per-page');
	const pagePrevButton = document.getElementById('enviadas-page-prev');
	const pageNextButton = document.getElementById('enviadas-page-next');
	const pageInfo = document.getElementById('enviadas-page-info');
	const modal = document.getElementById('enviadas-detail-modal');
	const modalTitle = document.getElementById('enviadas-modal-title');
	const modalSubtitle = document.getElementById('enviadas-modal-subtitle');
	const detailGrid = document.getElementById('enviadas-detail-grid');
	const evidenceGrid = document.getElementById('enviadas-evidence-grid');
	const evidenceCount = document.getElementById('enviadas-evidence-count');
	const downloadAllEvidenceBtn = document.getElementById('enviadas-download-all-evidence');
	const evidenceFolder = document.getElementById('enviadas-evidence-folder');
	const panelDetails = document.getElementById('enviadas-panel-details');
	const panelEvidence = document.getElementById('enviadas-panel-evidence');
	const tabDetails = document.getElementById('enviadas-tab-details');
	const tabEvidence = document.getElementById('enviadas-tab-evidence');

	const pendCard = document.getElementById('enviadas-pendencia-card');
	const pendStatus = document.getElementById('enviadas-pendencia-status');
	const pendResumo = document.getElementById('enviadas-pendencia-resumo');
	const pendComentario = document.getElementById('enviadas-pendencia-comentario');
	const pendFieldWrap = document.getElementById('enviadas-pendencia-field-wrap');
	const pendFieldList = document.getElementById('enviadas-pendencia-field-list');
	const pendEvidenceWrap = document.getElementById('enviadas-pendencia-evidence-wrap');
	const pendEvidenceTypes = document.getElementById('enviadas-pendencia-evidence-types');
	const pendCreateFolderBtn = document.getElementById('enviadas-pendencia-create-folder');
	const pendUploadBtn = document.getElementById('enviadas-pendencia-upload');
	const pendFeedback = document.getElementById('enviadas-pendencia-feedback');
	const pendUploadStatus = document.getElementById('enviadas-pendencia-upload-status');
	const pendProgressBar = document.getElementById('enviadas-pendencia-progress-bar');
	const pendProgressLabel = document.getElementById('enviadas-pendencia-progress-label');
	const pendProgressPercent = document.getElementById('enviadas-pendencia-progress-percent');

	const createFolderEvidenceBtn = document.getElementById('enviadas-create-folder-evidence');
	const createFolderMessage = document.getElementById('enviadas-create-folder-message');
	const evidenceUploadWrap = document.getElementById('enviadas-evidence-upload-wrap');
	const evidenceUploadTypes = document.getElementById('enviadas-evidence-upload-types');
	const evidenceUploadBtn = document.getElementById('enviadas-upload-evidence');
	const evidenceUploadStatus = document.getElementById('enviadas-evidence-upload-status');
	const evidenceProgressBar = document.getElementById('enviadas-evidence-progress-bar');
	const evidenceProgressLabel = document.getElementById('enviadas-evidence-progress-label');
	const evidenceProgressPercent = document.getElementById('enviadas-evidence-progress-percent');

	const closeButtons = [
		document.getElementById('enviadas-close-top'),
		document.getElementById('enviadas-close-bottom')
	].filter(Boolean);

	const PENDENCIA_TYPE_EVIDENCIA = 'FALTA_EVIDENCIA';
	const PENDENCIA_TYPE_INFO = 'INFO_INCORRETA';
	const ORIGEM_OPTIONS = [
		'Falha do processo do Fornecedor',
		'Falha proveniente da Embalagem'
	];
	const PENDING_EVIDENCE_CONFIG = {
		lote: { key: 'lote', label: 'Lote', fieldName: 'lote_files', inputId: 'pend-ev-lote', zoneId: 'pend-ev-zone-lote', countId: 'pend-ev-count-lote', previewId: 'pend-ev-preview-lote', clearId: 'pend-ev-clear-lote' },
		etiquetas: { key: 'etiquetas', label: 'Etiqueta', fieldName: 'etiquetas_files', inputId: 'pend-ev-etiquetas', zoneId: 'pend-ev-zone-etiquetas', countId: 'pend-ev-count-etiquetas', previewId: 'pend-ev-preview-etiquetas', clearId: 'pend-ev-clear-etiquetas' },
		pecaok: { key: 'pecaok', label: 'Peça OK', fieldName: 'pecaok_files', inputId: 'pend-ev-pecaok', zoneId: 'pend-ev-zone-pecaok', countId: 'pend-ev-count-pecaok', previewId: 'pend-ev-preview-pecaok', clearId: 'pend-ev-clear-pecaok' },
		pecang: { key: 'pecang', label: 'Peça NG', fieldName: 'pecang_files', inputId: 'pend-ev-pecang', zoneId: 'pend-ev-zone-pecang', countId: 'pend-ev-count-pecang', previewId: 'pend-ev-preview-pecang', clearId: 'pend-ev-clear-pecang' },
		evidencias: { key: 'evidencias', label: 'Evidências', fieldName: 'evidencias_files', inputId: 'pend-ev-evidencias', zoneId: 'pend-ev-zone-evidencias', countId: 'pend-ev-count-evidencias', previewId: 'pend-ev-preview-evidencias', clearId: 'pend-ev-clear-evidencias' }
	};
	const GENERAL_EVIDENCE_CONFIG = {
		lote: { key: 'lote', label: 'Lote', fieldName: 'lote_files', inputId: 'record-ev-lote', zoneId: 'record-ev-zone-lote', countId: 'record-ev-count-lote', previewId: 'record-ev-preview-lote', clearId: 'record-ev-clear-lote' },
		etiquetas: { key: 'etiquetas', label: 'Etiqueta', fieldName: 'etiquetas_files', inputId: 'record-ev-etiquetas', zoneId: 'record-ev-zone-etiquetas', countId: 'record-ev-count-etiquetas', previewId: 'record-ev-preview-etiquetas', clearId: 'record-ev-clear-etiquetas' },
		pecaok: { key: 'pecaok', label: 'Peça OK', fieldName: 'pecaok_files', inputId: 'record-ev-pecaok', zoneId: 'record-ev-zone-pecaok', countId: 'record-ev-count-pecaok', previewId: 'record-ev-preview-pecaok', clearId: 'record-ev-clear-pecaok' },
		pecang: { key: 'pecang', label: 'Peça NG', fieldName: 'pecang_files', inputId: 'record-ev-pecang', zoneId: 'record-ev-zone-pecang', countId: 'record-ev-count-pecang', previewId: 'record-ev-preview-pecang', clearId: 'record-ev-clear-pecang' },
		evidencias: { key: 'evidencias', label: 'Evidências', fieldName: 'evidencias_files', inputId: 'record-ev-evidencias', zoneId: 'record-ev-zone-evidencias', countId: 'record-ev-count-evidencias', previewId: 'record-ev-preview-evidencias', clearId: 'record-ev-clear-evidencias' }
	};
	const pendingEvidenceFilesState = Object.create(null);
	const pendingEvidencePreviewUrls = Object.create(null);
	const generalEvidenceFilesState = Object.create(null);
	const generalEvidencePreviewUrls = Object.create(null);
	const IMAGE_COMPRESSION = {
		maxDimension: 2200,
		jpegQuality: 0.78,
		minBytesForCompression: 350 * 1024
	};
	const INFO_FIELD_CONFIG = {
		part_number: { label: 'Part Number', kind: 'notice' },
		qtde: { label: 'Quantidade', kind: 'number', placeholder: 'Digite a quantidade' },
		lote: { label: 'Lote', kind: 'text', placeholder: 'Digite o lote' },
		lote_case: { label: 'Case', kind: 'text', placeholder: 'Digite o case' },
		origem: { label: 'Origem', kind: 'radio', options: ORIGEM_OPTIONS },
		descricao_problema: { label: 'Descrição', kind: 'textarea', placeholder: 'Descreva o problema observado...' },
		diferenca_okng: { label: 'DIF OK NG', kind: 'textarea', placeholder: 'Explique a diferença entre a peça OK e NG...' },
		teste_aba_resultado: { label: 'Teste e Resultado ABA', kind: 'aba' }
	};

	const statusBar = document.getElementById('enviadas-statusbar');
	const clearButton = document.getElementById('enviadas-clear');
	const COLSPAN = 5;
	let pendenciaValue = '';
	let listRequest = null;
	let searchTimer = null;
	let activeDetail = null;
	let currentPage = 1;
	let totalPages = 1;

	function notify(kind, message) {
		if (typeof window.showToast === 'function') {
			window.showToast(kind, message);
			return;
		}
		console.warn(String(message || ''));
	}

	function escapeHtml(value) {
		return String(value ?? '')
			.replace(/&/g, '&amp;')
			.replace(/</g, '&lt;')
			.replace(/>/g, '&gt;')
			.replace(/"/g, '&quot;')
			.replace(/'/g, '&#39;');
	}

	function setActiveTab(name) {
		const isEvidence = name === 'evidence';
		[[tabDetails, !isEvidence], [tabEvidence, isEvidence]].forEach(([tab, active]) => {
			tab?.classList.toggle('tab-active', active);
			tab?.setAttribute('aria-pressed', String(active));
			tab?.setAttribute('aria-selected', String(active));
		});
		panelDetails?.classList.toggle('hidden', isEvidence);
		panelEvidence?.classList.toggle('hidden', !isEvidence);
	}

	function renderLoadingRow() {
		if (!tbody || tbody.querySelector('.js-open-record')) return;
		tbody.innerHTML = `<tr><td colspan="${COLSPAN}" class="rq-empty"><span class="loading loading-spinner loading-sm"></span></td></tr>`;
	}

	function renderEmptyRow(message, isError = false) {
		if (!tbody) return;
		tbody.innerHTML = `<tr><td colspan="${COLSPAN}" class="rq-empty${isError ? ' is-error' : ''}"><i class="bi ${isError ? 'bi-exclamation-triangle' : 'bi-inbox'}" aria-hidden="true"></i>${escapeHtml(message)}${isError ? '<div class="mt-2"><button type="button" class="btn btn-xs btn-outline" data-action="retry"><i class="bi bi-arrow-clockwise" aria-hidden="true"></i> Tentar novamente</button></div>' : ''}</td></tr>`;
	}

	function pendenciaBadge(status, tipoLabel) {
		const normalized = String(status || '').trim().toUpperCase();
		if (!normalized) return '';
		const open = normalized === 'ABERTA';
		const title = tipoLabel ? ` title="${escapeHtml(tipoLabel)}"` : '';
		return `<span class="badge badge-sm ${open ? 'badge-warning' : 'badge-ghost'} gap-1 rq-type"${title}><i class="bi ${open ? 'bi-flag-fill' : 'bi-flag'}" aria-hidden="true"></i>${open ? 'Pendência aberta' : 'Pendência fechada'}</span>`;
	}

	function updateSelectOptions(selectEl, values, defaultLabel) {
		if (!selectEl) return;
		const currentValue = String(selectEl.value || '').trim();
		const unique = Array.from(new Set((Array.isArray(values) ? values : []).map((value) => String(value || '').trim()).filter(Boolean)));
		if (currentValue && !unique.includes(currentValue)) {
			unique.unshift(currentValue);
		}

		selectEl.innerHTML = [`<option value="">${escapeHtml(defaultLabel)}</option>`, ...unique.map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`)].join('');
		selectEl.value = currentValue;
	}

	function renderPagination(payload) {
		currentPage = Number(payload?.page || 1);
		totalPages = Math.max(1, Number(payload?.pages || 1));
		if (pageInfo) {
			pageInfo.textContent = `Página ${currentPage} de ${totalPages}`;
		}
		if (pagePrevButton) {
			pagePrevButton.disabled = currentPage <= 1;
		}
		if (pageNextButton) {
			pageNextButton.disabled = currentPage >= totalPages;
		}
	}

	function hasFilters() {
		return !!(String(searchInput?.value || '').trim() || tipoFilter?.value || marcaFilter?.value || dataFilter?.value || pendenciaValue);
	}

	function renderRows(items) {
		if (!tbody) return;
		if (!items.length) {
			renderEmptyRow(hasFilters() ? 'Nenhum ID encontrado com estes filtros.' : 'Nenhum ID enviado.');
			return;
		}
		tbody.innerHTML = items.map((item) => {
			const pendBadge = pendenciaBadge(item.pendencia_status, item.tipo_pendencia || '');
			const open = String(item.pendencia_status || '').toUpperCase() === 'ABERTA';
			return `
				<tr>
					<td class="rq-col-action">
						<button type="button" class="btn btn-xs ${open ? 'btn-warning' : 'btn-outline'} flex-nowrap gap-1 whitespace-nowrap js-open-record" data-source="${escapeHtml(item.source)}" data-id="${escapeHtml(item.id)}" aria-label="Abrir ${escapeHtml(item.bqr)}">
							<i class="bi ${item.can_view_evidence ? 'bi-images' : 'bi-card-text'}" aria-hidden="true"></i>${item.can_view_evidence ? 'Evidências' : 'Detalhes'}
						</button>
					</td>
					<td>
						<span class="rq-mono">${escapeHtml(item.bqr || '—')}</span>
						<span class="rq-sub flex flex-wrap gap-1"><span class="rq-type">${escapeHtml(item.tipo_id || '')}</span>${pendBadge}</span>
					</td>
					<td><span class="whitespace-nowrap">${escapeHtml(item.data || '—')}</span><span class="rq-sub rq-clamp" title="${escapeHtml(item.colaborador)}">${escapeHtml(item.colaborador || '')}</span></td>
					<td><span class="rq-clamp" title="${escapeHtml(item.modelo)}">${escapeHtml(item.modelo || '—')}</span><span class="rq-sub">${escapeHtml(item.marca || '')}</span></td>
					<td><span class="rq-mono">${escapeHtml(item.part_number || '—')}</span><span class="rq-sub rq-clamp" title="${escapeHtml(item.part_name)}">${escapeHtml(item.part_name || '')}</span></td>
				</tr>
			`;
		}).join('');
	}

	function renderSummary(payload) {
		const counts = payload?.filters?.pendencia_counts;
		statusBar?.querySelectorAll('[data-count]').forEach((node) => {
			const value = counts ? counts[node.dataset.count] : undefined;
			node.textContent = Number.isFinite(Number(value)) ? Number(value).toLocaleString('pt-BR') : '–';
		});
		if (!summary) return;
		const count = Number(payload?.total ?? payload?.count ?? 0);
		summary.textContent = count
			? `Mostrando ${payload.start || 0}–${payload.end || 0} de ${count.toLocaleString('pt-BR')} ID(s)`
			: 'Nenhum ID na seleção';
	}

	async function loadRows(options = {}) {
		if (options.resetPage) currentPage = 1;
		if (Number.isFinite(Number(options.page))) currentPage = Math.max(1, Number(options.page));
		clearButton?.classList.toggle('hidden', !hasFilters());
		listRequest?.abort();
		const controller = new AbortController();
		listRequest = controller;
		tbody?.setAttribute('aria-busy', 'true');
		try {
			renderLoadingRow();
			const url = new URL(listUrl, window.location.origin);
			const query = String(searchInput?.value || '').trim();
			const tipo = String(tipoFilter?.value || '').trim();
			const marca = String(marcaFilter?.value || '').trim();
			const data = String(dataFilter?.value || '').trim();
			const perPage = Number(perPageSelect?.value || 20);
			if (query) url.searchParams.set('q', query);
			if (tipo) url.searchParams.set('tipo', tipo);
			if (marca) url.searchParams.set('marca', marca);
			if (data) url.searchParams.set('data', data);
			if (pendenciaValue) url.searchParams.set('pendencia', pendenciaValue);
			url.searchParams.set('page', String(currentPage));
			url.searchParams.set('per_page', String(perPage));
			const response = await fetch(url.toString(), { headers: { Accept: 'application/json' }, signal: controller.signal });
			if (!(response.headers.get('Content-Type') || '').includes('application/json')) {
				throw new Error('Sessão expirada ou resposta inesperada. Recarregue a página.');
			}
			const payload = await response.json();
			if (listRequest !== controller) return;
			if (!payload || !payload.ok) {
				throw new Error((payload && payload.error) || 'Falha ao carregar IDs enviados.');
			}
			if (perPageSelect) perPageSelect.value = String(payload.per_page || perPage);
			updateSelectOptions(tipoFilter, payload?.filters?.tipos, 'Todos os tipos');
			updateSelectOptions(marcaFilter, payload?.filters?.marcas, 'Todas as marcas');
			renderRows(payload.items || []);
			renderSummary(payload);
			renderPagination(payload);
		} catch (error) {
			if (controller.signal.aborted) return;
			renderEmptyRow(error && error.message ? error.message : 'Falha ao carregar a listagem.', true);
			if (summary) summary.textContent = '';
		} finally {
			if (listRequest === controller) tbody?.setAttribute('aria-busy', 'false');
		}
	}

	function buildDetailUrl(source, id) {
		return detailUrlTemplate
			.replace('__SOURCE__', encodeURIComponent(String(source || '')))
			.replace('__RID__', encodeURIComponent(String(id || '')));
	}

	function buildActionUrl(template, source, id) {
		return String(template || '')
			.replace('__SOURCE__', encodeURIComponent(String(source || '')))
			.replace('__RID__', encodeURIComponent(String(id || '')));
	}

	function parseFileNameFromContentDisposition(headerValue) {
		const raw = String(headerValue || '');
		if (!raw) return '';
		const utf8Match = raw.match(/filename\*=UTF-8''([^;]+)/i);
		if (utf8Match && utf8Match[1]) {
			try { return decodeURIComponent(utf8Match[1]); } catch (_) {}
		}
		const asciiMatch = raw.match(/filename="?([^";]+)"?/i);
		return asciiMatch && asciiMatch[1] ? asciiMatch[1] : '';
	}

	function updateDownloadAllEvidenceButton(evidence) {
		if (!downloadAllEvidenceBtn) return;
		const total = Number(evidence?.total || 0);
		const canDownload = !!activeDetail && !!downloadEvidenceZipUrlTemplate && total > 0;
		downloadAllEvidenceBtn.classList.toggle('hidden', !canDownload);
		downloadAllEvidenceBtn.disabled = !canDownload;
	}

	async function downloadAllEvidenceZip() {
		if (!activeDetail || !downloadEvidenceZipUrlTemplate) return;
		const url = buildActionUrl(downloadEvidenceZipUrlTemplate, activeDetail.source, activeDetail.id);
		if (!url) return;

		downloadAllEvidenceBtn.disabled = true;
		try {
			const response = await fetch(url, {
				method: 'GET',
				headers: { Accept: 'application/zip,application/octet-stream' },
				credentials: 'same-origin',
			});

			if (!response.ok) {
				const payload = await response.json().catch(() => ({}));
				throw new Error(payload.error || 'Falha ao baixar evidências em ZIP.');
			}

			const fileBlob = await response.blob();
			const suggestedName = parseFileNameFromContentDisposition(response.headers.get('Content-Disposition')) || 'evidencias.zip';
			const blobUrl = URL.createObjectURL(fileBlob);
			const link = document.createElement('a');
			link.href = blobUrl;
			link.download = suggestedName;
			document.body.appendChild(link);
			link.click();
			link.remove();
			URL.revokeObjectURL(blobUrl);
		} catch (error) {
			notify('error', error && error.message ? error.message : 'Falha ao baixar evidências em ZIP.');
		} finally {
			updateDownloadAllEvidenceButton(activeDetail?.evidence || null);
		}
	}

	function renderRecordDetails(record) {
		if (!detailGrid) return;
		const LONG = new Set(['Descrição', 'Diferença OK/NG', 'Impacto', 'Resultado ABA', 'Contenção', 'Reparo', 'Part Name']);
		const groups = [
			['Identificação', 'bi-person-badge', [['BQR', record.bqr], ['Tipo', record.tipo_id], ['Data', record.data], ['Colaborador', record.colaborador]]],
			['Peça', 'bi-gear', [['Marca', record.marca], ['Versão', record.modelo], ['Part Number', record.part_number], ['Quantidade', record.qtde], ['Part Name', record.part_name]]],
			['Rastreio', 'bi-truck', [['Lote', record.lote], ['Case', record.lote_case], ['Origem', record.origem], ['Prédio', record.predio]]],
			['ABA', 'bi-clipboard2-pulse', [['Teste ABA', record.teste_aba], ['Resultado ABA', record.resultado_aba]]],
			['Falha', 'bi-exclamation-octagon', [['Grupo de Falha', record.grupo_falha], ['Modo de Falha', record.modo_falha], ['Local do Problema', record.local_problema], ['Descrição', record.descricao_problema], ['Diferença OK/NG', record.diferenca_okng], ['Impacto', record.impacto], ['Contenção', record.contencao], ['Reparo', record.reparo]], true]
		];
		detailGrid.innerHTML = groups.map(([title, icon, fields, wide]) => {
			const filled = fields.filter(([, value]) => String(value ?? '').trim());
			if (!filled.length) return '';
			return `<section class="rd-section${wide ? ' is-wide' : ''}"><h4><i class="bi ${icon}" aria-hidden="true"></i>${escapeHtml(title)}</h4><dl class="rd-kv">${filled.map(([label, value]) => `<div class="${LONG.has(label) || String(value).length > 60 ? 'is-long' : ''}"><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd></div>`).join('')}</dl></section>`;
		}).join('') || '<p class="rq-empty">Sem informações registradas.</p>';
	}

	function renderEvidence(evidence) {
		if (evidenceCount) {
			evidenceCount.textContent = `${Number(evidence?.total || 0)} arquivo(s) enviado(s)`;
		}
		if (tabEvidence) {
			tabEvidence.innerHTML = `<i class="bi bi-images" aria-hidden="true"></i>Evidências<span class="rq-count">${Number(evidence?.total || 0)}</span>`;
		}
		updateDownloadAllEvidenceButton(evidence);
		if (evidenceFolder) {
			evidenceFolder.textContent = evidence?.folder ? `Pasta: ${evidence.folder}` : '';
		}
		if (createFolderEvidenceBtn) {
			createFolderEvidenceBtn.classList.toggle('hidden', Number(evidence?.total || 0) > 0);
		}
		if (createFolderMessage) {
			createFolderMessage.textContent = Number(evidence?.total || 0) > 0 ? '' : 'Sem evidências detectadas para este ID.';
		}
		if (!evidenceGrid) return;

		const groups = Array.isArray(evidence?.groups) ? evidence.groups : [];
		const populatedGroups = groups.filter((group) => Number(group.count || 0) > 0);
		if (!populatedGroups.length) {
			evidenceGrid.innerHTML = '<div class="rq-empty" style="grid-column:1/-1"><i class="bi bi-image" aria-hidden="true"></i>Nenhuma evidência foi encontrada para este ID.</div>';
			return;
		}

		evidenceGrid.innerHTML = populatedGroups.map((group) => {
			const itemsHtml = (group.items || []).map((item) => {
				let mediaHtml = '<div class="grid h-full place-items-center text-base-content/60"><i class="bi bi-file-earmark text-2xl" aria-hidden="true"></i></div>';
				if (item.kind === 'image') {
					mediaHtml = `<img data-evidence-src="${escapeHtml(item.url)}" alt="${escapeHtml(item.name)}" loading="lazy" decoding="async">`;
				} else if (item.kind === 'video') {
					mediaHtml = `<video data-evidence-src="${escapeHtml(item.url)}" controls preload="none" playsinline></video><button type="button" data-evidence-play class="btn btn-sm absolute inset-0 m-auto w-fit h-fit" aria-label="Reproduzir vídeo"><i class="bi bi-play-fill" aria-hidden="true"></i> Reproduzir</button>`;
				}
				return `
					<article class="rq-media">
						<div class="rq-media-frame">${mediaHtml}</div>
						<div class="rq-media-meta">
							<span title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</span>
							<span class="text-base-content/60">${escapeHtml(item.size)}</span>
							<a href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-xs btn-square" aria-label="Abrir ${escapeHtml(item.name)} em nova aba" title="Abrir"><i class="bi bi-box-arrow-up-right" aria-hidden="true"></i></a>
						</div>
					</article>
				`;
			}).join('');
			return `<h4 class="rq-evidence-group">${escapeHtml(group.label)} <span class="badge badge-sm badge-outline">${escapeHtml(group.count)}</span></h4>${itemsHtml}`;
		}).join('');
	}

	function renderEvidenceUploadSection(canEditCorrections, evidence, pendencia) {
		if (!evidenceUploadWrap) return;
		const shouldShow = !!canEditCorrections;
		evidenceUploadWrap.classList.toggle('hidden', !shouldShow);
		if (!shouldShow) {
			resetGeneralEvidenceSelections();
			return;
		}
		const isSubparte = String(activeDetail?.record?.tipo_id || '').trim().toUpperCase().includes('SUB');
		renderGeneralEvidenceBoxes(isSubparte, ['evidencias']);
	}

	function updatePendingUploadProgress(percent, label) {
		const safePercent = Math.max(0, Math.min(100, Number(percent || 0)));
		if (pendUploadStatus) pendUploadStatus.classList.remove('hidden');
		if (pendProgressBar) pendProgressBar.value = safePercent;
		if (pendProgressLabel && label) pendProgressLabel.textContent = label;
		if (pendProgressPercent) pendProgressPercent.textContent = `${Math.round(safePercent)}%`;
	}

	function hidePendingUploadProgress() {
		if (pendUploadStatus) pendUploadStatus.classList.add('hidden');
		if (pendProgressBar) pendProgressBar.value = 0;
		if (pendProgressLabel) pendProgressLabel.textContent = 'Preparando envio...';
		if (pendProgressPercent) pendProgressPercent.textContent = '0%';
	}

	function updateEvidenceUploadProgress(percent, label) {
		const safePercent = Math.max(0, Math.min(100, Number(percent || 0)));
		if (evidenceUploadStatus) evidenceUploadStatus.classList.remove('hidden');
		if (evidenceProgressBar) evidenceProgressBar.value = safePercent;
		if (evidenceProgressLabel && label) evidenceProgressLabel.textContent = label;
		if (evidenceProgressPercent) evidenceProgressPercent.textContent = `${Math.round(safePercent)}%`;
	}

	function hideEvidenceUploadProgress() {
		if (evidenceUploadStatus) evidenceUploadStatus.classList.add('hidden');
		if (evidenceProgressBar) evidenceProgressBar.value = 0;
		if (evidenceProgressLabel) evidenceProgressLabel.textContent = 'Preparando envio...';
		if (evidenceProgressPercent) evidenceProgressPercent.textContent = '0%';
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

	function loadImageElement(file) {
		return new Promise((resolve, reject) => {
			const reader = new FileReader();
			reader.onerror = () => reject(new Error('Falha ao ler imagem para compressão.'));
			reader.onload = () => {
				const img = new Image();
				img.onload = () => resolve(img);
				img.onerror = () => reject(new Error('Falha ao carregar imagem para compressão.'));
				img.src = reader.result;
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

	async function compressEvidenceImage(file) {
		if (!file || !canCompressEvidenceImage(file) || file.size < IMAGE_COMPRESSION.minBytesForCompression) {
			return file;
		}

		try {
			const image = await loadImageElement(file);
			const maxDimension = IMAGE_COMPRESSION.maxDimension;
			const scale = Math.min(1, maxDimension / Math.max(image.naturalWidth || 1, image.naturalHeight || 1));
			const width = Math.max(1, Math.round((image.naturalWidth || 1) * scale));
			const height = Math.max(1, Math.round((image.naturalHeight || 1) * scale));

			const canvas = document.createElement('canvas');
			canvas.width = width;
			canvas.height = height;
			const context = canvas.getContext('2d', { alpha: true });
			if (!context) return file;
			context.drawImage(image, 0, 0, width, height);

			const blob = await canvasToBlob(canvas, 'image/jpeg', IMAGE_COMPRESSION.jpegQuality);
			if (!blob || blob.size >= file.size * 0.95) {
				return file;
			}

			return new File([blob], renameFileExtension(file.name, '.jpg'), {
				type: 'image/jpeg',
				lastModified: Date.now()
			});
		} catch (_) {
			return file;
		}
	}

	function getPendingEvidenceFiles(inputId) {
		return Array.isArray(pendingEvidenceFilesState[inputId]) ? pendingEvidenceFilesState[inputId] : [];
	}

	function revokePendingEvidencePreviewUrls(inputId) {
		(pendingEvidencePreviewUrls[inputId] || []).forEach((url) => {
			try {
				URL.revokeObjectURL(url);
			} catch (_) {}
		});
		pendingEvidencePreviewUrls[inputId] = [];
	}

	function syncPendingEvidenceInputFiles(inputId) {
		const input = document.getElementById(inputId);
		if (!input || typeof DataTransfer === 'undefined') return;
		const transfer = new DataTransfer();
		getPendingEvidenceFiles(inputId).forEach((file) => transfer.items.add(file));
		input.files = transfer.files;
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

	function renderPendingEvidenceFiles(config) {
		const files = getPendingEvidenceFiles(config.inputId);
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

		revokePendingEvidencePreviewUrls(config.inputId);
		previewEl.innerHTML = '';

		if (!files.length) {
			previewEl.innerHTML = '<div class="col-span-full rounded-lg border border-dashed border-base-300 px-3 py-4 text-center text-xs text-base-content/60">Nenhum arquivo selecionado.</div>';
			return;
		}

		files.forEach((file) => {
			const previewUrl = URL.createObjectURL(file);
			pendingEvidencePreviewUrls[config.inputId] = pendingEvidencePreviewUrls[config.inputId] || [];
			pendingEvidencePreviewUrls[config.inputId].push(previewUrl);

			const card = document.createElement('div');
			card.className = 'rounded-lg overflow-hidden border border-base-300 bg-base-100';
			const mediaWrap = document.createElement('div');
			mediaWrap.className = 'aspect-square bg-neutral/10 flex items-center justify-center overflow-hidden';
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
			meta.innerHTML = `<p class="text-[11px] leading-tight break-all">${escapeHtml(file.name)}</p>`;
			card.appendChild(mediaWrap);
			card.appendChild(meta);
			previewEl.appendChild(card);
		});
	}

	function clearPendingEvidenceSelection(inputId) {
		pendingEvidenceFilesState[inputId] = [];
		syncPendingEvidenceInputFiles(inputId);
		const config = Object.values(PENDING_EVIDENCE_CONFIG).find((item) => item.inputId === inputId);
		if (config) renderPendingEvidenceFiles(config);
	}

	function bindPendingEvidenceBox(config) {
		const input = document.getElementById(config.inputId);
		const clearBtn = document.getElementById(config.clearId);
		const zone = document.getElementById(config.zoneId);
		if (!input || !zone) return;

		pendingEvidenceFilesState[config.inputId] = pendingEvidenceFilesState[config.inputId] || [];
		renderPendingEvidenceFiles(config);

		input.addEventListener('change', () => {
			pendingEvidenceFilesState[config.inputId] = mergeEvidenceFiles(getPendingEvidenceFiles(config.inputId), input.files);
			syncPendingEvidenceInputFiles(config.inputId);
			renderPendingEvidenceFiles(config);
		});

		clearBtn?.addEventListener('click', () => clearPendingEvidenceSelection(config.inputId));

		if (!isDesktopDropEnabled()) return;
		['dragenter', 'dragover'].forEach((eventName) => {
			zone.addEventListener(eventName, (event) => {
				event.preventDefault();
				zone.classList.add('border-primary', 'bg-primary/5');
			});
		});
		['dragleave', 'drop'].forEach((eventName) => {
			zone.addEventListener(eventName, (event) => {
				event.preventDefault();
				zone.classList.toggle('border-primary', getPendingEvidenceFiles(config.inputId).length > 0);
				zone.classList.toggle('bg-primary/5', getPendingEvidenceFiles(config.inputId).length > 0);
			});
		});
		zone.addEventListener('drop', (event) => {
			const files = event.dataTransfer?.files;
			if (!files || !files.length) return;
			pendingEvidenceFilesState[config.inputId] = mergeEvidenceFiles(getPendingEvidenceFiles(config.inputId), files);
			syncPendingEvidenceInputFiles(config.inputId);
			renderPendingEvidenceFiles(config);
		});
	}

	function resetPendingEvidenceSelections() {
		Object.values(PENDING_EVIDENCE_CONFIG).forEach((config) => {
			revokePendingEvidencePreviewUrls(config.inputId);
			pendingEvidenceFilesState[config.inputId] = [];
		});
		if (pendEvidenceTypes) pendEvidenceTypes.innerHTML = '';
		hidePendingUploadProgress();
	}

	function renderPendingEvidenceBoxes(items) {
		resetPendingEvidenceSelections();
		if (!pendEvidenceTypes) return;
		if (!items.length) {
			pendEvidenceTypes.innerHTML = '';
			return;
		}

		pendEvidenceTypes.innerHTML = items.map((item) => {
			const config = PENDING_EVIDENCE_CONFIG[item.key];
			if (!config) return '';
			return `
				<div id="${escapeHtml(config.zoneId)}" class="card bg-base-200 border border-base-300 transition-colors evidence-dropzone">
					<div class="card-body p-3 gap-3">
						<div class="flex items-center justify-between gap-2">
							<h4 class="font-semibold">${escapeHtml(item.label || config.label)}</h4>
							<span id="${escapeHtml(config.countId)}" class="badge badge-outline">0 itens</span>
						</div>
						<div class="rounded-xl border border-dashed border-base-300 bg-base-100/70 p-3 text-center space-y-2 cursor-pointer">
							<p class="text-sm font-medium">Clique para selecionar</p>
							<p class="text-xs text-base-content/60">Arraste imagens ou vídeos aqui no desktop</p>
							<input id="${escapeHtml(config.inputId)}" type="file" class="file-input file-input-bordered file-input-sm w-full" accept="image/*,video/*" multiple>
						</div>
						<div id="${escapeHtml(config.previewId)}" class="grid grid-cols-2 gap-2"></div>
						<button type="button" id="${escapeHtml(config.clearId)}" class="btn btn-ghost btn-xs justify-start hidden">Limpar seleção</button>
					</div>
				</div>
			`;
		}).join('');

		items.forEach((item) => {
			const config = PENDING_EVIDENCE_CONFIG[item.key];
			if (config) bindPendingEvidenceBox(config);
		});
	}

	function getGeneralEvidenceFiles(inputId) {
		return Array.isArray(generalEvidenceFilesState[inputId]) ? generalEvidenceFilesState[inputId] : [];
	}

	function revokeGeneralEvidencePreviewUrls(inputId) {
		(generalEvidencePreviewUrls[inputId] || []).forEach((url) => {
			try {
				URL.revokeObjectURL(url);
			} catch (_) {}
		});
		generalEvidencePreviewUrls[inputId] = [];
	}

	function syncGeneralEvidenceInputFiles(inputId) {
		const input = document.getElementById(inputId);
		if (!input || typeof DataTransfer === 'undefined') return;
		const transfer = new DataTransfer();
		getGeneralEvidenceFiles(inputId).forEach((file) => transfer.items.add(file));
		input.files = transfer.files;
	}

	function renderGeneralEvidenceFiles(config) {
		const files = getGeneralEvidenceFiles(config.inputId);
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

		revokeGeneralEvidencePreviewUrls(config.inputId);
		previewEl.innerHTML = '';

		if (!files.length) {
			previewEl.innerHTML = '<div class="col-span-full rounded-lg border border-dashed border-base-300 px-3 py-4 text-center text-xs text-base-content/60">Nenhum arquivo selecionado.</div>';
			return;
		}

		files.forEach((file) => {
			const previewUrl = URL.createObjectURL(file);
			generalEvidencePreviewUrls[config.inputId] = generalEvidencePreviewUrls[config.inputId] || [];
			generalEvidencePreviewUrls[config.inputId].push(previewUrl);

			const card = document.createElement('div');
			card.className = 'rounded-lg overflow-hidden border border-base-300 bg-base-100';
			const mediaWrap = document.createElement('div');
			mediaWrap.className = 'aspect-square bg-neutral/10 flex items-center justify-center overflow-hidden';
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
			meta.innerHTML = `<p class="text-[11px] leading-tight break-all">${escapeHtml(file.name)}</p>`;
			card.appendChild(mediaWrap);
			card.appendChild(meta);
			previewEl.appendChild(card);
		});
	}

	function clearGeneralEvidenceSelection(inputId) {
		generalEvidenceFilesState[inputId] = [];
		syncGeneralEvidenceInputFiles(inputId);
		const config = Object.values(GENERAL_EVIDENCE_CONFIG).find((item) => item.inputId === inputId);
		if (config) renderGeneralEvidenceFiles(config);
	}

	function bindGeneralEvidenceBox(config) {
		const input = document.getElementById(config.inputId);
		const clearBtn = document.getElementById(config.clearId);
		const zone = document.getElementById(config.zoneId);
		if (!input || !zone) return;

		generalEvidenceFilesState[config.inputId] = generalEvidenceFilesState[config.inputId] || [];
		renderGeneralEvidenceFiles(config);

		input.addEventListener('change', () => {
			generalEvidenceFilesState[config.inputId] = mergeEvidenceFiles(getGeneralEvidenceFiles(config.inputId), input.files);
			syncGeneralEvidenceInputFiles(config.inputId);
			renderGeneralEvidenceFiles(config);
		});

		clearBtn?.addEventListener('click', () => clearGeneralEvidenceSelection(config.inputId));

		if (!isDesktopDropEnabled()) return;
		['dragenter', 'dragover'].forEach((eventName) => {
			zone.addEventListener(eventName, (event) => {
				event.preventDefault();
				zone.classList.add('border-primary', 'bg-primary/5');
			});
		});
		['dragleave', 'drop'].forEach((eventName) => {
			zone.addEventListener(eventName, (event) => {
				event.preventDefault();
				zone.classList.toggle('border-primary', getGeneralEvidenceFiles(config.inputId).length > 0);
				zone.classList.toggle('bg-primary/5', getGeneralEvidenceFiles(config.inputId).length > 0);
			});
		});
		zone.addEventListener('drop', (event) => {
			const files = event.dataTransfer?.files;
			if (!files || !files.length) return;
			generalEvidenceFilesState[config.inputId] = mergeEvidenceFiles(getGeneralEvidenceFiles(config.inputId), files);
			syncGeneralEvidenceInputFiles(config.inputId);
			renderGeneralEvidenceFiles(config);
		});
	}

	function resetGeneralEvidenceSelections() {
		Object.values(GENERAL_EVIDENCE_CONFIG).forEach((config) => {
			revokeGeneralEvidencePreviewUrls(config.inputId);
			generalEvidenceFilesState[config.inputId] = [];
		});
		if (evidenceUploadTypes) evidenceUploadTypes.innerHTML = '';
		hideEvidenceUploadProgress();
	}

	function renderGeneralEvidenceBoxes(isSubparte = false, allowedKeys = null) {
		resetGeneralEvidenceSelections();
		if (!evidenceUploadTypes) return;
		const allowedSet = Array.isArray(allowedKeys) && allowedKeys.length
			? new Set(allowedKeys.map((key) => String(key || '').trim().toLowerCase()).filter(Boolean))
			: null;
		const items = Object.values(GENERAL_EVIDENCE_CONFIG)
			.filter((config) => !allowedSet || allowedSet.has(String(config.key || '').trim().toLowerCase()))
			.filter((config) => !(isSubparte && config.key === 'etiquetas'))
			.map((config) => {
				if (isSubparte && config.key === 'evidencias') {
					return { ...config, label: 'Foto Subparte' };
				}
				return config;
			});
		evidenceUploadTypes.innerHTML = items.map((config) => `
			<div id="${escapeHtml(config.zoneId)}" class="card bg-base-200 border border-base-300 transition-colors evidence-dropzone">
				<div class="card-body p-3 gap-3">
					<div class="flex items-center justify-between gap-2">
						<h4 class="font-semibold">${escapeHtml(config.label)}</h4>
						<span id="${escapeHtml(config.countId)}" class="badge badge-outline">0 itens</span>
					</div>
					<div class="rounded-xl border border-dashed border-base-300 bg-base-100/70 p-3 text-center space-y-2 cursor-pointer">
						<p class="text-sm font-medium">Clique para selecionar</p>
						<p class="text-xs text-base-content/60">Arraste imagens ou vídeos aqui no desktop</p>
						<input id="${escapeHtml(config.inputId)}" type="file" class="file-input file-input-bordered file-input-sm w-full" accept="image/*,video/*" multiple>
					</div>
					<div id="${escapeHtml(config.previewId)}" class="grid grid-cols-2 gap-2"></div>
					<button type="button" id="${escapeHtml(config.clearId)}" class="btn btn-ghost btn-xs justify-start hidden">Limpar seleção</button>
				</div>
			</div>
		`).join('');

		items.forEach((config) => bindGeneralEvidenceBox(config));
	}

	async function buildCompressedPendingEvidencePayload(items) {
		const compressedByField = Object.create(null);
		const queue = items.flatMap((item) => {
			const config = PENDING_EVIDENCE_CONFIG[item.key];
			if (!config) return [];
			return getPendingEvidenceFiles(config.inputId).map((file) => ({ config, file }));
		});
		const total = queue.length;
		let processed = 0;
		let compressedCount = 0;

		for (const entry of queue) {
			updatePendingUploadProgress(total ? (processed / total) * 35 : 0, `Preparando arquivos (${processed}/${total})`);
			const preparedFile = await compressEvidenceImage(entry.file);
			if (preparedFile !== entry.file) compressedCount += 1;
			compressedByField[entry.config.fieldName] = compressedByField[entry.config.fieldName] || [];
			compressedByField[entry.config.fieldName].push(preparedFile);
			processed += 1;
		}

		updatePendingUploadProgress(total ? 35 : 0, `Preparação concluída${compressedCount ? `, ${compressedCount} imagem(ns) reduzida(s)` : ''}.`);
		return { compressedByField, total };
	}

	async function buildCompressedGeneralEvidencePayload() {
		const compressedByField = Object.create(null);
		const queue = Object.values(GENERAL_EVIDENCE_CONFIG).flatMap((config) => {
			return getGeneralEvidenceFiles(config.inputId).map((file) => ({ config, file }));
		});
		const total = queue.length;
		let processed = 0;
		let compressedCount = 0;

		for (const entry of queue) {
			updateEvidenceUploadProgress(total ? (processed / total) * 35 : 0, `Preparando arquivos (${processed}/${total})`);
			const preparedFile = await compressEvidenceImage(entry.file);
			if (preparedFile !== entry.file) compressedCount += 1;
			compressedByField[entry.config.fieldName] = compressedByField[entry.config.fieldName] || [];
			compressedByField[entry.config.fieldName].push(preparedFile);
			processed += 1;
		}

		updateEvidenceUploadProgress(total ? 35 : 0, `Preparação concluída${compressedCount ? `, ${compressedCount} imagem(ns) reduzida(s)` : ''}.`);
		return { compressedByField, total, compressedCount };
	}

	function uploadPendingEvidenceFormData(url, formData) {
		return new Promise((resolve, reject) => {
			const xhr = new XMLHttpRequest();
			xhr.open('POST', url, true);
			xhr.responseType = 'json';

			xhr.upload.addEventListener('progress', (event) => {
				if (!event.lengthComputable) {
					updatePendingUploadProgress(60, 'Enviando arquivos...');
					return;
				}
				const percent = 35 + ((event.loaded / event.total) * 65);
				updatePendingUploadProgress(percent, 'Enviando arquivos...');
			});

			xhr.addEventListener('load', () => {
				const json = parseJsonUploadResponse(xhr);
				if (xhr.status >= 200 && xhr.status < 300 && json && json.ok) {
					updatePendingUploadProgress(100, 'Upload concluído.');
					resolve(json);
					return;
				}
				reject(new Error((json && json.error) || 'Falha ao enviar evidências pendentes.'));
			});

			xhr.addEventListener('error', () => reject(new Error('Falha de rede durante o upload.')));
			xhr.addEventListener('abort', () => reject(new Error('Upload cancelado.')));
			xhr.send(formData);
		});
	}

	function parseJsonUploadResponse(xhr) {
		if (xhr.response && typeof xhr.response === 'object') {
			return xhr.response;
		}
		if (typeof xhr.responseText === 'string' && xhr.responseText) {
			try {
				return JSON.parse(xhr.responseText);
			} catch (_err) {
				return null;
			}
		}
		return null;
	}

	function uploadEvidenceFormData(url, formData) {
		return new Promise((resolve, reject) => {
			const xhr = new XMLHttpRequest();
			xhr.open('POST', url, true);
			xhr.responseType = 'json';

			xhr.upload.addEventListener('progress', (event) => {
				if (!event.lengthComputable) {
					updateEvidenceUploadProgress(60, 'Enviando arquivos...');
					return;
				}
				const percent = 35 + ((event.loaded / event.total) * 65);
				updateEvidenceUploadProgress(percent, 'Enviando arquivos...');
			});

			xhr.addEventListener('load', () => {
				const json = parseJsonUploadResponse(xhr);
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

	function resetPendenciaUi() {
		pendCard?.classList.add('hidden');
		pendFieldWrap?.classList.add('hidden');
		pendEvidenceWrap?.classList.add('hidden');
		if (pendFieldList) pendFieldList.innerHTML = '';
		if (pendFeedback) pendFeedback.textContent = '';
		resetPendingEvidenceSelections();
	}

	function renderPendenciaEntriesSummary(entries) {
		return entries.map((entry) => {
			const labels = Array.isArray(entry?.itens_pendencia_labels) ? entry.itens_pendencia_labels : [];
			if (!labels.length) {
				return entry?.tipo_pendencia_label || entry?.tipo_pendencia || 'Pendência';
			}
			return `${entry.tipo_pendencia_label || entry.tipo_pendencia || 'Pendência'}: ${labels.join(', ')}`;
		}).filter(Boolean).join(' | ');
	}

	function infoFieldValue(record, fieldKey) {
		if (fieldKey === 'teste_aba_resultado') {
			return {
				teste_aba: String(record?.teste_aba || '').trim().toUpperCase(),
				resultado_aba: String(record?.resultado_aba || '')
			};
		}
		return record && Object.prototype.hasOwnProperty.call(record, fieldKey) ? (record[fieldKey] ?? '') : '';
	}

	function renderInfoFieldEditor(field, record) {
		const config = INFO_FIELD_CONFIG[field.key] || { label: field.label || field.key, kind: 'text' };
		const currentValue = infoFieldValue(record, field.key);
		let controlHtml = '';
		if (config.kind === 'notice') {
			// A troca de peça segue o fluxo Marca › Carro › Versão › Peça na tela de Pendências.
			return `<div class="rounded-lg border border-info/40 bg-info/10 px-3 py-2 text-sm"><strong>${escapeHtml(config.label)}:</strong> ${escapeHtml(record?.part_number || '—')} · ${escapeHtml(record?.part_name || '')}<br><span class="text-xs text-base-content/70">A correção do Part Number é feita em Reclamações › Pendências, escolhendo marca, carro, versão e peça.</span></div>`;
		}

		if (config.kind === 'number' || config.kind === 'text') {
			controlHtml = `
				<input
					class="input input-bordered flex-1 js-pendencia-field-input"
					data-field="${escapeHtml(field.key)}"
					type="${config.kind === 'number' ? 'number' : 'text'}"
					placeholder="${escapeHtml(config.placeholder || '')}"
					value="${escapeHtml(currentValue)}"
				/>
			`;
		} else if (config.kind === 'textarea') {
			controlHtml = `
				<textarea
					class="textarea textarea-bordered w-full js-pendencia-field-input"
					data-field="${escapeHtml(field.key)}"
					rows="4"
					placeholder="${escapeHtml(config.placeholder || '')}"
				>${escapeHtml(currentValue)}</textarea>
			`;
		} else if (config.kind === 'radio') {
			controlHtml = `
				<div class="space-y-2">
					${config.options.map((option) => `
						<label class="flex items-start gap-3 cursor-pointer rounded-lg border border-base-300 px-3 py-2">
							<input
								type="radio"
								name="pendencia-radio-${escapeHtml(field.key)}"
								class="radio radio-primary js-pendencia-field-radio"
								data-field="${escapeHtml(field.key)}"
								value="${escapeHtml(option)}"
								${String(currentValue) === option ? 'checked' : ''}
							/>
							<span>${escapeHtml(option)}</span>
						</label>
					`).join('')}
				</div>
			`;
		} else if (config.kind === 'aba') {
			const testeAba = currentValue.teste_aba || '';
			const resultadoAba = currentValue.resultado_aba || '';
			const showResult = testeAba === 'SIM';
			controlHtml = `
				<div class="space-y-3">
					<div class="space-y-2">
						<label class="flex items-center gap-3 cursor-pointer rounded-lg border border-base-300 px-3 py-2">
							<input type="radio" name="pendencia-aba-${escapeHtml(field.key)}" class="radio radio-primary js-pendencia-aba-radio" data-field="${escapeHtml(field.key)}" value="SIM" ${testeAba === 'SIM' ? 'checked' : ''}>
							<span>Sim</span>
						</label>
						<label class="flex items-center gap-3 cursor-pointer rounded-lg border border-base-300 px-3 py-2">
							<input type="radio" name="pendencia-aba-${escapeHtml(field.key)}" class="radio radio-primary js-pendencia-aba-radio" data-field="${escapeHtml(field.key)}" value="NAO" ${testeAba === 'NAO' ? 'checked' : ''}>
							<span>Não</span>
						</label>
					</div>
					<div class="js-pendencia-aba-result ${showResult ? '' : 'hidden'}" data-field="${escapeHtml(field.key)}">
						<textarea class="textarea textarea-bordered w-full js-pendencia-aba-text" data-field="${escapeHtml(field.key)}" rows="4" placeholder="Descreva o resultado do Teste ABA...">${escapeHtml(resultadoAba)}</textarea>
					</div>
				</div>
			`;
		}

		return `
			<div class="rounded-xl border border-base-300 bg-base-100 p-3 space-y-3" data-field-row="${escapeHtml(field.key)}">
				<p class="text-sm font-medium">${escapeHtml(config.label)}</p>
				${controlHtml}
				<div class="flex flex-wrap gap-2">
					<button type="button" class="btn btn-sm btn-primary js-pendencia-save-field" data-field="${escapeHtml(field.key)}">Salvar Correção</button>
				</div>
			</div>
		`;
	}

	function collectFieldUpdatePayload(field, rowElement) {
		if (!rowElement) {
			return { ok: false, error: 'Bloco do campo não encontrado.' };
		}
		if (field === 'qtde') {
			const input = rowElement.querySelector('.js-pendencia-field-input');
			const value = String(input?.value || '').trim();
			if (!value) return { ok: false, error: 'Informe a nova quantidade.' };
			return { ok: true, value };
		}
		if (field === 'lote' || field === 'lote_case') {
			const input = rowElement.querySelector('.js-pendencia-field-input');
			const value = String(input?.value || '').trim();
			if (!value) return { ok: false, error: 'Informe o novo valor do campo.' };
			return { ok: true, value };
		}
		if (field === 'origem') {
			const selected = rowElement.querySelector('.js-pendencia-field-radio:checked');
			const value = String(selected?.value || '').trim();
			if (!value) return { ok: false, error: 'Selecione a origem correta.' };
			return { ok: true, value };
		}
		if (field === 'descricao_problema' || field === 'diferenca_okng') {
			const input = rowElement.querySelector('.js-pendencia-field-input');
			const value = String(input?.value || '').trim();
			if (!value) return { ok: false, error: 'Informe o conteúdo da correção.' };
			return { ok: true, value };
		}
		if (field === 'teste_aba_resultado') {
			const selected = rowElement.querySelector('.js-pendencia-aba-radio:checked');
			const testeAba = String(selected?.value || '').trim().toUpperCase();
			const textarea = rowElement.querySelector('.js-pendencia-aba-text');
			const resultadoAba = String(textarea?.value || '').trim();
			if (!testeAba) return { ok: false, error: 'Selecione uma opção para o Teste ABA.' };
			if (testeAba === 'SIM' && !resultadoAba) {
				return { ok: false, error: 'Informe o resultado do Teste ABA.' };
			}
			return { ok: true, value: { teste_aba: testeAba, resultado_aba: resultadoAba } };
		}
		return { ok: false, error: 'Campo de correção não suportado.' };
	}

	function toggleAbaResultVisibility(field) {
		const row = pendFieldList?.querySelector(`[data-field-row="${field}"]`);
		if (!row) return;
		const selected = row.querySelector('.js-pendencia-aba-radio:checked');
		const resultWrap = row.querySelector('.js-pendencia-aba-result');
		const shouldShow = String(selected?.value || '').trim().toUpperCase() === 'SIM';
		resultWrap?.classList.toggle('hidden', !shouldShow);
		if (!shouldShow) {
			const textarea = row.querySelector('.js-pendencia-aba-text');
			if (textarea) textarea.value = '';
		}
	}

	function renderPendenciaSection(record, pendencia, canEditCorrections, canEditInfoFields) {
		resetPendenciaUi();
		if (!pendencia) return;
		const isSubparte = String(record?.tipo_id || '').trim().toUpperCase().includes('SUB');

		const pendenciaEntries = Array.isArray(pendencia.pendencias) ? pendencia.pendencias : [];
		const status = String(pendencia.status || '').trim().toUpperCase();
		pendCard?.classList.remove('hidden');
		if (pendStatus) {
			pendStatus.textContent = status || 'SEM STATUS';
			pendStatus.classList.toggle('badge-warning', status === 'ABERTA');
			pendStatus.classList.toggle('badge-success', status === 'FECHADA');
		}
		if (pendResumo) {
			pendResumo.textContent = renderPendenciaEntriesSummary(pendenciaEntries) || `${pendencia.tipo_pendencia_label || pendencia.tipo_pendencia || 'Pendência'} · ${pendencia.item_pendencia_label || pendencia.item_pendencia || 'Item não informado'}`;
		}
		if (pendComentario) {
			pendComentario.textContent = pendencia.comentario ? `Observação: ${pendencia.comentario}` : '';
		}

		if (status !== 'ABERTA') {
			if (pendFeedback) pendFeedback.textContent = 'Esta pendência está fechada.';
			return;
		}

		if (!canEditCorrections) {
			if (pendFeedback) pendFeedback.textContent = 'Somente o usuário emissor pode executar as correções desta pendência em Reclamações Enviadas.';
			return;
		}

		const infoFields = [];
		const evidenceItems = [];
		pendenciaEntries.forEach((entry) => {
			const tipoPendencia = String(entry?.tipo_pendencia || '').trim().toUpperCase();
			if (tipoPendencia === PENDENCIA_TYPE_INFO) {
				const fieldKeys = Array.isArray(entry.itens_pendencia) ? entry.itens_pendencia : [];
				const fieldLabels = Array.isArray(entry.itens_pendencia_labels) ? entry.itens_pendencia_labels : [];
				fieldKeys.forEach((fieldKey, index) => {
					if (!fieldKey || infoFields.some((item) => item.key === fieldKey)) return;
					infoFields.push({ key: fieldKey, label: fieldLabels[index] || fieldKey });
				});
			}
			if (tipoPendencia === PENDENCIA_TYPE_EVIDENCIA) {
				const itemKeys = Array.isArray(entry.itens_pendencia) ? entry.itens_pendencia : [];
				const itemLabels = Array.isArray(entry.itens_pendencia_labels) ? entry.itens_pendencia_labels : [];
				itemKeys.forEach((itemKey, index) => {
					if (!itemKey || evidenceItems.some((item) => item.key === itemKey)) return;
					evidenceItems.push({ key: itemKey, label: itemLabels[index] || itemKey });
				});
			}
		});

		if (infoFields.length && canEditInfoFields) {
			pendFieldWrap?.classList.remove('hidden');
			if (pendFieldList) {
				pendFieldList.innerHTML = infoFields.map((field) => renderInfoFieldEditor(field, record)).join('');
				if (infoFields.some((field) => field.key === 'teste_aba_resultado')) {
					toggleAbaResultVisibility('teste_aba_resultado');
				}
			}
		} else if (infoFields.length && !canEditInfoFields) {
			if (pendFeedback) pendFeedback.textContent = 'Correção de campos disponível apenas para o emissor em IDs da origem Atual.';
		}

		if (evidenceItems.length) {
			const finalEvidenceItems = isSubparte
				? evidenceItems
					.filter((item) => String(item.key || '').trim().toLowerCase() !== 'etiquetas')
					.map((item) => {
						if (String(item.key || '').trim().toLowerCase() === 'evidencias') {
							return { ...item, label: 'Foto Subparte' };
						}
						return item;
					})
				: evidenceItems;
			pendEvidenceWrap?.classList.remove('hidden');
			renderPendingEvidenceBoxes(finalEvidenceItems);
		}
	}

	function openModal() {
		if (!modal) return;
		if (typeof modal.showModal === 'function') {
			modal.showModal();
			modal.classList.add('modal-open');
		}
	}

	function closeModal() {
		detailRequest?.abort();
		if (evidenceGrid) evidenceGrid.replaceChildren();
		if (!modal) return;
		activeDetail = null;
		resetPendenciaUi();
		resetGeneralEvidenceSelections();
		try {
			if (typeof modal.close === 'function' && modal.open) {
				modal.close();
			}
		} catch (_) {}
		modal.classList.remove('modal-open');
	}

	async function createFolderForActive() {
		if (!activeDetail) return;
		const url = buildActionUrl(createFolderUrlTemplate, activeDetail.source, activeDetail.id);
		if (!url) return;
		const response = await fetch(url, {
			method: 'POST',
			headers: { Accept: 'application/json' },
			credentials: 'same-origin'
		});
		const payload = await response.json().catch(() => ({ ok: false }));
		if (!response.ok || !payload || !payload.ok) {
			throw new Error((payload && payload.error) || 'Falha ao criar pasta de evidências.');
		}
		return payload;
	}

	async function reloadActiveDetail(preferredTab) {
		if (!activeDetail) return;
		await openRecord(activeDetail.source, activeDetail.id, preferredTab || 'details');
	}

	let detailRequest = null;
	async function openRecord(source, id, preferredTab) {
		detailRequest?.abort();
		const controller = new AbortController();
		detailRequest = controller;
		try {
			if (modalTitle) modalTitle.textContent = 'Carregando...';
			if (modalSubtitle) modalSubtitle.textContent = 'Buscando detalhes e evidências.';
			if (detailGrid) detailGrid.innerHTML = '<div class="rq-empty is-wide" style="grid-column:1/-1"><span class="loading loading-spinner loading-sm"></span></div>';
			if (evidenceGrid) evidenceGrid.innerHTML = '<div class="rq-empty" style="grid-column:1/-1"><span class="loading loading-spinner loading-sm"></span></div>';
			resetPendenciaUi();
			setActiveTab(preferredTab === 'details' ? 'details' : 'evidence');
			openModal();

			const response = await fetch(buildDetailUrl(source, id), { signal: controller.signal, headers: { Accept: 'application/json' } });
			const payload = await response.json();
			if (controller.signal.aborted || detailRequest !== controller) return;
			if (!payload || !payload.ok) {
				throw new Error((payload && payload.error) || 'Falha ao carregar detalhes do ID.');
			}

			const record = payload.record || {};
			activeDetail = {
				source,
				id,
				record,
				evidence: payload.evidence || {},
				pendencia: payload.pendencia || null,
				canEditCorrections: !!payload.can_edit_corrections,
				canEditInfoFields: !!payload.can_edit_info_fields,
			};

			if (modalTitle) modalTitle.textContent = record.bqr || 'Detalhes do ID';
			if (modalSubtitle) modalSubtitle.textContent = `${record.part_number || 'Sem PN'} · ${record.part_name || 'Sem descrição'}`;
			renderRecordDetails(record);
			renderPendenciaSection(
				record,
				payload.pendencia,
				!!payload.can_edit_corrections,
				!!payload.can_edit_info_fields,
			);
			renderEvidence(payload.evidence || {});
			renderEvidenceUploadSection(!!payload.can_edit_corrections, payload.evidence || {}, payload.pendencia || null);
		} catch (error) {
			if (controller.signal.aborted || detailRequest !== controller) return;
			if (modalTitle) modalTitle.textContent = 'Falha ao carregar';
			if (modalSubtitle) modalSubtitle.textContent = error && error.message ? error.message : 'Não foi possível abrir o registro.';
			if (detailGrid) detailGrid.innerHTML = '';
			if (evidenceGrid) {
				evidenceGrid.innerHTML = `<div class="rq-empty is-error" style="grid-column:1/-1"><i class="bi bi-exclamation-triangle" aria-hidden="true"></i>${escapeHtml(error && error.message ? error.message : 'Falha ao abrir o registro.')}</div>`;
			}
		}
	}

	tabDetails?.addEventListener('click', () => setActiveTab('details'));
	tabEvidence?.addEventListener('click', () => setActiveTab('evidence'));
	closeButtons.forEach((button) => button.addEventListener('click', closeModal));
	modal?.addEventListener('close', closeModal);
	modal?.addEventListener('cancel', closeModal);

	searchInput?.addEventListener('input', () => {
		window.clearTimeout(searchTimer);
		searchTimer = window.setTimeout(() => {
			loadRows({ resetPage: true });
		}, 250);
	});
	tipoFilter?.addEventListener('change', () => loadRows({ resetPage: true }));
	marcaFilter?.addEventListener('change', () => loadRows({ resetPage: true }));
	dataFilter?.addEventListener('change', () => loadRows({ resetPage: true }));
	perPageSelect?.addEventListener('change', () => loadRows({ resetPage: true }));
	pagePrevButton?.addEventListener('click', () => {
		if (currentPage > 1) {
			loadRows({ page: currentPage - 1 });
		}
	});
	pageNextButton?.addEventListener('click', () => {
		if (currentPage < totalPages) {
			loadRows({ page: currentPage + 1 });
		}
	});

	statusBar?.addEventListener('click', (event) => {
		const button = event.target.closest('[data-pendencia]');
		if (!button || button.dataset.pendencia === pendenciaValue) return;
		pendenciaValue = button.dataset.pendencia || '';
		statusBar.querySelectorAll('[data-pendencia]').forEach((item) => item.setAttribute('aria-pressed', String(item === button)));
		loadRows({ resetPage: true });
	});
	clearButton?.addEventListener('click', () => {
		if (searchInput) searchInput.value = '';
		[tipoFilter, marcaFilter, dataFilter].forEach((control) => { if (control) control.value = ''; });
		pendenciaValue = '';
		statusBar?.querySelectorAll('[data-pendencia]').forEach((item) => item.setAttribute('aria-pressed', String(item.dataset.pendencia === '')));
		loadRows({ resetPage: true });
		searchInput?.focus();
	});

	tbody?.addEventListener('click', (event) => {
		if (event.target.closest('[data-action="retry"]')) {
			loadRows();
			return;
		}
		const button = event.target.closest('.js-open-record');
		if (!button) return;
		openRecord(button.dataset.source || '', button.dataset.id || '');
	});

	createFolderEvidenceBtn?.addEventListener('click', async () => {
		if (!activeDetail) return;
		try {
			const payload = await createFolderForActive();
			if (createFolderMessage) {
				createFolderMessage.textContent = payload.exists
					? `Pasta já existia: ${payload.folder}`
					: `Pasta criada: ${payload.folder}`;
			}
			notify(payload.exists ? 'warning' : 'success', payload.exists ? 'Pasta já existente.' : 'Pasta criada com sucesso.');
			reloadActiveDetail('evidence');
		} catch (error) {
			notify('error', error && error.message ? error.message : 'Falha ao criar pasta.');
		}
	});

	evidenceUploadBtn?.addEventListener('click', async () => {
		if (!activeDetail) return;
		const hasAnyFile = Object.values(GENERAL_EVIDENCE_CONFIG).some((config) => getGeneralEvidenceFiles(config.inputId).length > 0);
		if (!hasAnyFile) {
			notify('warning', 'Selecione ao menos um arquivo na caixa disponível.');
			return;
		}

		try {
			const url = buildActionUrl(uploadEvidenceUrlTemplate, activeDetail.source, activeDetail.id);
			const formData = new FormData();
			const payloadInfo = await buildCompressedGeneralEvidencePayload();
			Object.entries(payloadInfo.compressedByField).forEach(([fieldName, files]) => {
				files.forEach((fileItem) => formData.append(fieldName, fileItem));
			});
			const payload = await uploadEvidenceFormData(url, formData);
			notify('success', `${Number(payload.count || 0)} arquivo(s) enviado(s) com sucesso.`);
			reloadActiveDetail('evidence');
		} catch (error) {
			notify('error', error && error.message ? error.message : 'Falha ao enviar evidências.');
		} finally {
			window.setTimeout(hideEvidenceUploadProgress, 800);
		}
	});

	downloadAllEvidenceBtn?.addEventListener('click', async () => {
		await downloadAllEvidenceZip();
	});

	pendCreateFolderBtn?.addEventListener('click', async () => {
		if (!activeDetail) return;
		try {
			const payload = await createFolderForActive();
			if (pendFeedback) {
				pendFeedback.textContent = payload.exists
					? `A pasta já existia: ${payload.folder}`
					: `Pasta criada: ${payload.folder}`;
			}
			notify(payload.exists ? 'warning' : 'success', payload.exists ? 'Pasta já existente.' : 'Pasta criada com sucesso.');
		} catch (error) {
			notify('error', error && error.message ? error.message : 'Falha ao criar pasta.');
		}
	});

	pendFieldList?.addEventListener('change', (event) => {
		const radio = event.target.closest('.js-pendencia-aba-radio');
		if (!radio) return;
		toggleAbaResultVisibility(String(radio.dataset.field || ''));
	});

	pendFieldList?.addEventListener('click', async (event) => {
		if (!activeDetail) return;
		const button = event.target.closest('.js-pendencia-save-field');
		if (!button) return;
		const field = String(button.dataset.field || '').trim();
		const row = pendFieldList.querySelector(`[data-field-row="${field}"]`);
		if (!field) {
			notify('warning', 'Campo de correção não identificado.');
			return;
		}

		const payloadData = collectFieldUpdatePayload(field, row);
		if (!payloadData.ok) {
			notify('warning', payloadData.error || 'Informe um valor válido para o campo.');
			return;
		}

		try {
			const url = buildActionUrl(updateFieldUrlTemplate, activeDetail.source, activeDetail.id);
			button.disabled = true;
			const response = await fetch(url, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json',
					Accept: 'application/json'
				},
				credentials: 'same-origin',
				body: JSON.stringify({ field, value: payloadData.value })
			});
			const payload = await response.json().catch(() => ({ ok: false }));
			if (!response.ok || !payload || !payload.ok) {
				throw new Error((payload && payload.error) || 'Falha ao salvar correção do campo.');
			}
			if (pendFeedback) {
				pendFeedback.textContent = `Campo ${payload.field_label || payload.field} atualizado com sucesso.`;
			}
			notify('success', 'Correção salva com sucesso.');
			reloadActiveDetail('details');
		} catch (error) {
			notify('error', error && error.message ? error.message : 'Falha ao salvar correção.');
		} finally {
			button.disabled = false;
		}
	});

	pendUploadBtn?.addEventListener('click', async () => {
		if (!activeDetail) return;
		const isSubparte = String(activeDetail?.record?.tipo_id || '').trim().toUpperCase().includes('SUB');
		const evidenceItems = Array.isArray(activeDetail?.pendencia?.pendencias)
			? activeDetail.pendencia.pendencias
				.filter((entry) => String(entry?.tipo_pendencia || '').trim().toUpperCase() === PENDENCIA_TYPE_EVIDENCIA)
				.flatMap((entry) => (entry.itens_pendencia || []).map((item, index) => ({
					key: item,
					label: (entry.itens_pendencia_labels || [])[index] || item
				})))
			: [];
		const uniqueEvidenceItems = evidenceItems
			.filter((item, index, list) => item.key && list.findIndex((candidate) => candidate.key === item.key) === index)
			.filter((item) => !(isSubparte && String(item.key || '').trim().toLowerCase() === 'etiquetas'))
			.map((item) => {
				if (isSubparte && String(item.key || '').trim().toLowerCase() === 'evidencias') {
					return { ...item, label: 'Foto Subparte' };
				}
				return item;
			});
		if (!uniqueEvidenceItems.length) {
			notify('warning', 'Não há tipos de evidência pendentes disponíveis para envio.');
			return;
		}

		const hasAnyFile = uniqueEvidenceItems.some((item) => {
			const config = PENDING_EVIDENCE_CONFIG[item.key];
			return config && getPendingEvidenceFiles(config.inputId).length > 0;
		});
		if (!hasAnyFile) {
			notify('warning', 'Selecione ao menos um arquivo em uma das caixas de evidência pendente.');
			return;
		}

		try {
			const url = buildActionUrl(uploadPendingUrlTemplate, activeDetail.source, activeDetail.id);
			const formData = new FormData();
			const payloadInfo = await buildCompressedPendingEvidencePayload(uniqueEvidenceItems);
			uniqueEvidenceItems.forEach((item) => formData.append('item_pendencia', item.key));
			Object.entries(payloadInfo.compressedByField).forEach(([fieldName, files]) => {
				files.forEach((fileItem) => formData.append(fieldName, fileItem));
			});
			const payload = await uploadPendingEvidenceFormData(url, formData);
			if (pendFeedback) {
				pendFeedback.textContent = `${Number(payload.count || 0)} arquivo(s) enviados com o mesmo padrão de nomes do fluxo de ID.`;
			}
			notify('success', 'Evidência pendente enviada com sucesso.');
			reloadActiveDetail('evidence');
		} catch (error) {
			notify('error', error && error.message ? error.message : 'Falha ao enviar evidências.');
		} finally {
			window.setTimeout(hidePendingUploadProgress, 800);
		}
	});

	const requestedSource = new URLSearchParams(window.location.search).get('open_source') || '';
	const requestedId = new URLSearchParams(window.location.search).get('open_id') || '';
	const requestedTab = new URLSearchParams(window.location.search).get('open_tab') || 'details';

	loadRows().finally(() => {
		if (requestedSource && requestedId) {
			openRecord(requestedSource, requestedId, requestedTab);
		}
	});
});
