document.addEventListener('DOMContentLoaded', () => {
	const dataEl = document.getElementById('acs-data');
	if (!dataEl) return;

	const NAV_CONFIG = parseDatasetJson(dataEl.dataset.navConfig);
	const SYSTEM_TITLES = parseDatasetJson(dataEl.dataset.systemTitles);
	const ACCESS_DATA = buildAccessData(NAV_CONFIG, SYSTEM_TITLES);
	const ESTACAO_ADMIN = 'ADMINISTRADOR';
	const ESTACAO_PENDENTE = 'PENDENTE';
	const PODE_ATRIBUIR_ADMIN = dataEl.dataset.podeAdmin === '1';
	const STATIC_SETORES = [];   // vêm do catálogo (Usuários › Catálogo) via filters.setores
	const TURNO_OPTIONS = ['1°', '2°', '3°', 'ADM', '12*36'];
	const STATIC_CARGOS = [];   // idem, filters.cargos

	const mainTabs = Array.from(document.querySelectorAll('.tab-btn'));
	const mainPanels = Array.from(document.querySelectorAll('.tab-panel'));
	const modeTabs = Array.from(document.querySelectorAll('.acs-mode'));
	const stepTabs = Array.from(document.querySelectorAll('.acs-step'));
	const stepPanels = Array.from(document.querySelectorAll('.acs-step-panel'));

	const usersTable = document.getElementById('tbl-usuarios');
	const usersTableBody = document.querySelector('#tbl-usuarios tbody');
	const userSearch = document.getElementById('usu-search');
	const userSetor = document.getElementById('usu-setor');
	const userEstacao = document.getElementById('usu-estacao');
	const userCargo = document.getElementById('usu-cargo');
	const userTurno = document.getElementById('usu-turno');
	const userPageSize = document.getElementById('usu-page-size');
	const userPrev = document.getElementById('usu-prev');
	const userNext = document.getElementById('usu-next');
	const userPageLabel = document.getElementById('usu-page-label');
	const userKpiFiltered = document.getElementById('usu-kpi-filtered');
	const userKpiTotal = document.getElementById('usu-kpi-total');
	const userKpiSetores = document.getElementById('usu-kpi-setores');
	const userKpiScopes = document.getElementById('usu-kpi-scopes');

	const userDetailEmpty = document.getElementById('usu-detail-empty');
	const userDetailContent = document.getElementById('usu-detail-content');
	const userDetailName = document.getElementById('usu-detail-name');
	const userDetailMeta = document.getElementById('usu-detail-meta');
	const userDetailBadges = document.getElementById('usu-detail-badges');
	const userDetailKpis = document.getElementById('usu-detail-kpis');
	const userDetailSystems = document.getElementById('usu-detail-systems');

	const editModal = document.getElementById('usu-edit-modal');
	const editCard = document.getElementById('usu-edit-card');
	if (editModal && editModal.parentElement !== document.body) document.body.appendChild(editModal);   // fora do layout: menu lateral e barra superior não cobrem o popup
	const editTitle = document.getElementById('usu-edit-title');
	const editNome = document.getElementById('usu-edit-nome');
	const editSetor = document.getElementById('usu-edit-setor');
	const editCargo = document.getElementById('usu-edit-cargo');
	const editTurno = document.getElementById('usu-edit-turno');
	const editEmail = document.getElementById('usu-edit-email');
	const editEstacoes = document.getElementById('usu-edit-estacoes');
	const editStatus = document.getElementById('usu-edit-status');
	const editClose = document.getElementById('usu-edit-close');
	const editCancel = document.getElementById('usu-edit-cancel');
	const editSave = document.getElementById('usu-edit-save');
	const editReset = document.getElementById('usu-edit-reset');

	const globalBlock = document.getElementById('acs-global-block');
	const scopeBlock = document.getElementById('acs-scope-block');
	const userBlock = document.getElementById('acs-user-block');
	const scopeSetor = document.getElementById('acs-scope-setor');
	const scopeCargo = document.getElementById('acs-scope-cargo');
	const estacaoSelect = document.getElementById('acs-estacao');
	const cargoSelect = scopeCargo;   // um só seletor de cargo: sozinho vale para o cargo; com setor, para setor+cargo
	const accessUser = document.getElementById('acs-usuario');
	const adminAlert = document.getElementById('acs-alert-admin');
	const targetTitle = document.getElementById('acs-target-title');
	const targetSubtitle = document.getElementById('acs-target-subtitle');
	const accessResolutionNote = document.getElementById('acs-resolution-note');
	const accessKpiEnabled = document.getElementById('acs-kpi-enabled');
	const accessKpiInteract = document.getElementById('acs-kpi-interact');
	const accessKpiRules = document.getElementById('acs-kpi-rules');
	const accessKpiSystems = document.getElementById('acs-kpi-systems');
	const globalIndicator = document.getElementById('acs-global-indicator');
	const accessReset = document.getElementById('acs-reset');
	const accessSave = document.getElementById('acs-save');
	const accessStatus = document.getElementById('acs-status');
	const menusTableBody = document.querySelector('#acs-menus tbody');
	const submenusTableBody = document.querySelector('#acs-submenus tbody');
	const pagesTableBody = document.querySelector('#acs-pages tbody');
	const systemPicker = document.getElementById('acs-system-picker');
	const menuPicker = document.getElementById('acs-menu-picker');
	const pageSearch = document.getElementById('acs-page-search');
	const individualSearch = document.getElementById('acs-user-search');

	const usersState = {
		page: 1,
		perPage: parseInt((userPageSize && userPageSize.value) || '10', 10),
		q: '',
		setor: '',
		estacao: '',
		cargo: '',
		turno: '',
		total: 0,
		pages: 1,
		items: [],
		filters: { setores: [], estacoes: [], cargos: [] },
		selectedMatricula: '',
	};

	const catalogState = {
		items: [],
		filters: { setores: [], estacoes: [], cargos: [] },
	};

	const accessState = {
		mode: 'global',
		selectedSistema: ACCESS_DATA[0] ? ACCESS_DATA[0].sistema : '',
		selectedSubmenu: ACCESS_DATA[0] && ACCESS_DATA[0].menus[0] ? ACCESS_DATA[0].menus[0].menu : '',
		rules: {},
		isAdminTarget: false,
	};

	let searchTimer = null;

	function parseDatasetJson(value) {
		try {
			return value ? JSON.parse(value) : {};
		} catch (_) {
			return {};
		}
	}

	function esc(value) { return window.QAPP.esc(value); }

	function padMatricula(value) {
		const raw = String(value == null ? '' : value).trim();
		return raw ? raw.padStart(7, '0') : '';
	}

	function normalizeUpper(value) {
		return String(value || '').trim().toUpperCase();
	}

	function normalizeLower(value) {
		return String(value || '').trim().toLowerCase();
	}

	function estacaoLabel(value) {
		return normalizeUpper(value) === ESTACAO_PENDENTE ? 'Pendente (aguardando aprovação)' : (value || '');
	}

	function buildAccessData(navConfig, systemTitles) {
		return Object.entries(navConfig || {}).map(([sistema, sections]) => ({
			sistema,
			label: systemTitles[sistema] || sistema,
			menus: (sections || []).map((section) => ({
				menu: section.title || '',
				paginas: (section.items || []).map((item) => item.text || '').filter(Boolean),
			})).filter((menu) => menu.menu && menu.paginas.length),
		})).filter((system) => system.menus.length);
	}

	function emptyRuleState() {
		return {};
	}

	function ensureRuleEntry(state, sistema, menu, pagina) {
		if (!state[sistema]) state[sistema] = {};
		if (!state[sistema][menu]) state[sistema][menu] = {};
		if (!state[sistema][menu][pagina]) state[sistema][menu][pagina] = { visualizar: false, interagir: false };
		return state[sistema][menu][pagina];
	}

	function buildRuleState(items) {
		const state = emptyRuleState();
		(items || []).forEach((item) => {
			if (!(item && item.sistema && item.menu && item.pagina)) return;
			const entry = ensureRuleEntry(state, item.sistema, item.menu, item.pagina);
			entry.visualizar = !!item.visualizar || !!item.interagir;
			entry.interagir = !!item.interagir;
		});
		return state;
	}

	function buildFullRuleState() {
		const state = emptyRuleState();
		ACCESS_DATA.forEach((system) => {
			system.menus.forEach((menu) => {
				menu.paginas.forEach((pagina) => {
					const entry = ensureRuleEntry(state, system.sistema, menu.menu, pagina);
					entry.visualizar = true;
					entry.interagir = true;
				});
			});
		});
		return state;
	}

	function collectRuleItems(state) {
		const items = [];
		ACCESS_DATA.forEach((system) => {
			system.menus.forEach((menu) => {
				menu.paginas.forEach((pagina) => {
					const entry = (((state[system.sistema] || {})[menu.menu] || {})[pagina]) || { visualizar: false, interagir: false };
					if (entry.visualizar || entry.interagir) {
						items.push({
							sistema: system.sistema,
							menu: menu.menu,
							pagina,
							visualizar: !!entry.visualizar,
							interagir: !!entry.interagir,
						});
					}
				});
			});
		});
		return items;
	}

	function countRules(state) {
		const items = collectRuleItems(state);
		return {
			enabled: items.length,
			interact: items.filter((item) => item.interagir).length,
			systems: new Set(items.map((item) => item.sistema)).size,
			rules: items.length,
		};
	}

	function systemRuleState(state, sistemaKey) {
		const system = ACCESS_DATA.find((item) => item.sistema === sistemaKey);
		if (!system) {
			return { total: 0, viewCount: 0, interactCount: 0, viewAll: false, viewAny: false, interactAll: false, interactAny: false };
		}
		let total = 0;
		let viewCount = 0;
		let interactCount = 0;
		system.menus.forEach((menu) => {
			menu.paginas.forEach((pagina) => {
				total += 1;
				const entry = (((state[sistemaKey] || {})[menu.menu] || {})[pagina]) || { visualizar: false, interagir: false };
				if (entry.visualizar) viewCount += 1;
				if (entry.interagir) interactCount += 1;
			});
		});
		return {
			total,
			viewCount,
			interactCount,
			viewAll: total > 0 && viewCount === total,
			viewAny: viewCount > 0,
			interactAll: total > 0 && interactCount === total,
			interactAny: interactCount > 0,
		};
	}

	function submenuRuleState(state, sistemaKey, menuKey) {
		const system = ACCESS_DATA.find((item) => item.sistema === sistemaKey);
		const menu = system ? system.menus.find((item) => item.menu === menuKey) : null;
		if (!menu) {
			return { total: 0, viewCount: 0, interactCount: 0, viewAll: false, viewAny: false, interactAll: false, interactAny: false };
		}
		let total = 0;
		let viewCount = 0;
		let interactCount = 0;
		menu.paginas.forEach((pagina) => {
			total += 1;
			const entry = (((state[sistemaKey] || {})[menuKey] || {})[pagina]) || { visualizar: false, interagir: false };
			if (entry.visualizar) viewCount += 1;
			if (entry.interagir) interactCount += 1;
		});
		return {
			total,
			viewCount,
			interactCount,
			viewAll: total > 0 && viewCount === total,
			viewAny: viewCount > 0,
			interactAll: total > 0 && interactCount === total,
			interactAny: interactCount > 0,
		};
	}

	function currentAccessUser() {
		const selected = padMatricula(accessUser && accessUser.value);
		return catalogState.items.find((item) => padMatricula(item.Matricula) === selected) || null;
	}

	function hasAccessTarget() {
		if (accessState.mode === 'global') {
			return true;
		}
		if (accessState.mode === 'user') {
			return !!padMatricula(accessUser && accessUser.value);
		}
		if (accessState.mode === 'cargo') {
			return !!normalizeUpper(cargoSelect && cargoSelect.value);
		}
		if (accessState.mode === 'estacao') {
			return !!normalizeUpper(estacaoSelect && estacaoSelect.value);
		}
		return !!normalizeUpper(scopeSetor && scopeSetor.value);
		}

	function renderAccessResolutionNote() {
		if (!accessResolutionNote) return;

		if (accessState.mode === 'global') {
			accessResolutionNote.innerHTML = '<strong>Acesso Global.</strong> Esta é a base mínima do QAPP: tudo que estiver marcado aqui será liberado para todos os usuários comuns, independentemente de setor, cargo e estação.';
			return;
		}

		if (accessState.mode === 'cargo') {
			const cargo = normalizeUpper(cargoSelect && cargoSelect.value);
			accessResolutionNote.innerHTML = cargo
				? `<strong>Regra do cargo ${esc(cargo)}.</strong> O que você marcar aqui é somado ao que o usuário já recebe pelo setor, estações e exceções individuais. Vale para qualquer setor.`
				: '<strong>Cargo ainda não selecionado.</strong> Escolha um cargo para liberar páginas a todos que o exercem.';
			return;
		}

		if (accessState.isAdminTarget) {
			accessResolutionNote.innerHTML = accessState.mode === 'estacao'
				? '<strong>Estação administrativa.</strong> Quem tem a estação ADMINISTRADOR não depende de regra salva: o sistema libera acesso total.'
				: '<strong>Administrador selecionado.</strong> Exceções individuais não se aplicam a quem já possui acesso total.';
			return;
		}

		if (accessState.mode === 'estacao') {
			const estacao = normalizeUpper(estacaoSelect && estacaoSelect.value);
			accessResolutionNote.innerHTML = estacao
				? `<strong>Regra da estação ${esc(estacao)}.</strong> O que você marcar aqui é somado ao que o usuário já recebe pelo setor, cargo e exceções individuais, para todos que têm esta estação.`
				: '<strong>Estação ainda não selecionada.</strong> Escolha uma estação para liberar páginas a todos que trabalham nela.';
			return;
		}

		if (accessState.mode === 'scope') {
			const setor = normalizeUpper(scopeSetor && scopeSetor.value);
			const cargo = normalizeUpper(scopeCargo && scopeCargo.value);
			if (!setor) {
				accessResolutionNote.innerHTML = '<strong>Nada selecionado.</strong> Escolha um setor (sozinho vale para todos do setor), um setor com cargo, só um cargo ou uma estação.';
				return;
			}
			accessResolutionNote.innerHTML = cargo
				? `<strong>Base do escopo ${esc(setor)} / ${esc(cargo)}.</strong> Tudo o que você salvar aqui será herdado por usuários desse setor e cargo.`
				: `<strong>Base do setor ${esc(setor)}.</strong> Tudo o que você salvar aqui vale para todos os cargos deste setor.`;
			return;
		}

		const user = currentAccessUser();
		if (!user) {
			accessResolutionNote.innerHTML = '<strong>Exceção ainda não selecionada.</strong> Escolha um usuário para ajustar somente desvios pontuais sobre a base herdada do seu setor, cargo e estações.';
			return;
		}
		accessResolutionNote.innerHTML = `<strong>Exceção individual para ${esc(user.Nome || padMatricula(user.Matricula))}.</strong> Essas marcações somam-se à base herdada de ${esc(user.Setor || '-')} / ${esc(user.Cargo || '-')} sem abrir o mesmo acesso para todo o escopo.`;
	}

	function setAccessStatus(message) {
		if (accessStatus) accessStatus.textContent = message || '';
	}

	function showMainTab(tabName) {
		mainPanels.forEach((panel) => {
			panel.hidden = panel.dataset.tabPanel !== tabName;
		});
		mainTabs.forEach((tab) => {
			const active = tab.dataset.tab === tabName;
			tab.classList.toggle('tab-active', active);
			tab.setAttribute('aria-selected', active ? 'true' : 'false');
			tab.tabIndex = active ? 0 : -1;
		});
	}

	function showStep(stepName) {
		if (systemPicker) {
			stepPanels.forEach((panel) => { panel.hidden = false; });
			return;
		}
		stepPanels.forEach((panel) => {
			panel.hidden = panel.dataset.stepPanel !== stepName;
		});
		stepTabs.forEach((tab) => {
			const active = tab.dataset.step === stepName;
			tab.classList.toggle('tab-active', active);
			tab.setAttribute('aria-selected', active ? 'true' : 'false');
		});
	}

	function resolveGrupoMode() {
		if (normalizeUpper(estacaoSelect && estacaoSelect.value)) return 'estacao';
		if (normalizeUpper(scopeSetor && scopeSetor.value)) return 'scope';
		if (normalizeUpper(scopeCargo && scopeCargo.value)) return 'cargo';
		return 'scope';
	}

	function onGrupoChange(origem) {
		if (origem === 'estacao' && estacaoSelect && estacaoSelect.value) {
			if (scopeSetor) scopeSetor.value = '';
			if (scopeCargo) scopeCargo.value = '';
		} else if (origem !== 'estacao' && estacaoSelect) {
			estacaoSelect.value = '';
		}
		accessState.mode = resolveGrupoMode();
		syncAccessHeader();
		loadCurrentAccessTarget();
	}

	function showAccessMode(modeName) {
		if (modeName === 'grupo') modeName = resolveGrupoMode();
		accessState.mode = modeName;
		const uiMode = ['scope', 'cargo', 'estacao'].includes(modeName) ? 'grupo' : modeName;
		modeTabs.forEach((tab) => {
			const active = tab.dataset.mode === uiMode;
			tab.classList.toggle('tab-active', active);
			tab.setAttribute('aria-selected', active ? 'true' : 'false');
			tab.tabIndex = active ? 0 : -1;
		});
		if (globalBlock) globalBlock.classList.toggle('hidden', modeName !== 'global');
		if (scopeBlock) scopeBlock.classList.toggle('hidden', uiMode !== 'grupo');
		if (userBlock) userBlock.classList.toggle('hidden', modeName !== 'user');
syncAccessHeader();
		loadCurrentAccessTarget();
	}

	function fillSelect(selectEl, values, placeholder, currentValue) {
		if (!selectEl) return;
		const current = String(currentValue || '');
		const unique = Array.from(new Set((values || []).map((value) => String(value || '').trim()).filter(Boolean)));
		if (current && !unique.includes(current)) unique.unshift(current);
		selectEl.innerHTML = [`<option value="">${esc(placeholder || 'Selecione')}</option>`]
			.concat(unique.map((value) => `<option value="${esc(value)}">${esc(value)}</option>`))
			.join('');
		selectEl.value = current;
	}

	function mergedSetores() {
		return Array.from(new Set([].concat(STATIC_SETORES, catalogState.filters.setores || []).map(normalizeUpper).filter(Boolean)));
	}

	function mergedCargos() {
		return Array.from(new Set([].concat(STATIC_CARGOS, catalogState.filters.cargos || []).map(normalizeUpper).filter(Boolean)));
	}

	function syncFilterOptions(filters) {
		usersState.filters = filters || usersState.filters;
		fillSelect(userSetor, filters.setores || [], 'Todos os setores', usersState.setor);
		fillSelect(userEstacao, (filters.estacoes || []).concat(['SEM']), 'Todas as estações', usersState.estacao);
		if (userEstacao) {
			const semEstacao = userEstacao.querySelector('option[value="SEM"]');
			if (semEstacao) semEstacao.textContent = 'Sem estação';
		}
		fillSelect(userCargo, filters.cargos || [], 'Todos os cargos', usersState.cargo);
		fillSelect(userTurno, TURNO_OPTIONS.concat(['SEM']), 'Todos os turnos', usersState.turno);
		if (userTurno) {
			const semOption = userTurno.querySelector('option[value="SEM"]');
			if (semOption) semOption.textContent = 'Sem turno';
		}
		fillSelect(scopeSetor, mergedSetores(), 'Escolha um setor', scopeSetor ? scopeSetor.value : '');
		fillSelect(cargoSelect, mergedCargos(), 'Escolha um cargo', cargoSelect ? cargoSelect.value : '');
		fillSelect(scopeCargo, mergedCargos(), 'Escolha um cargo', scopeCargo ? scopeCargo.value : '');
		fillSelect(estacaoSelect, (filters.estacoes || []).filter((e) => e !== ESTACAO_ADMIN).concat([ESTACAO_ADMIN]), 'Escolha uma estação', estacaoSelect ? estacaoSelect.value : '');
		fillSelect(editSetor, mergedSetores(), 'Selecione', editSetor ? editSetor.value : '');
		fillSelect(editCargo, mergedCargos(), 'Selecione', editCargo ? editCargo.value : '');
}

	function populateUserSelector() {
		if (!accessUser) return;
		const currentValue = accessUser.value;
		const options = ['<option value="">Escolha um usuario</option>'];
		catalogState.items.forEach((user) => {
			const mat = padMatricula(user.Matricula);
			const query = normalizeLower(individualSearch?.value || '');
			if (mat !== currentValue && query && !normalizeLower(`${mat} ${user.Nome || ''}`).includes(query)) return;
			options.push(`<option value="${esc(mat)}">${esc(`${mat} - ${user.Nome || ''}`)}</option>`);
		});
		accessUser.innerHTML = options.join('');
		accessUser.value = currentValue;
	}

	function renderUsersTable() {
		if (!usersTableBody) return;
		if (!usersState.items.length) {
			usersTableBody.innerHTML = '<tr><td colspan="7" class="text-center text-base-content/60 py-6">Nenhum usuario encontrado.</td></tr>';
			return;
		}
		usersTableBody.innerHTML = usersState.items.map((user) => {
			const mat = padMatricula(user.Matricula);
			const selected = mat === padMatricula(usersState.selectedMatricula);
			return `
				<tr class="${selected ? 'user-row-selected' : ''} cursor-pointer" data-select-user="${esc(mat)}">
					<td>
						<div class="flex flex-col gap-1">
							<span class="font-semibold">${esc(user.Nome || '-')}</span>
							<span class="text-xs text-base-content/60">${esc(user.Colaborador || '')}</span>
						</div>
					</td>
					<td class="font-mono">${esc(mat)}</td>
<td><span class="badge registros-badge badge-info">${esc(user.Setor || '-')}</span></td>
					<td>${esc(user.Cargo || '-')}</td>
					<td>${user.Turno ? `<span class="badge badge-ghost badge-sm whitespace-nowrap">${esc(user.Turno)}</span>` : '<span class="text-base-content/40">-</span>'}</td>
					<td>${user.Estacao ? esc(user.Estacao) : '<span class="text-base-content/40">-</span>'}</td>
					<td class="text-right">
						<div class="flex gap-1 justify-end">
						<button type="button" class="btn btn-ghost btn-xs btn-square access-row-action" data-action="access" data-mat="${esc(mat)}" title="Configurar acessos" aria-label="Configurar acessos"><i class="bi bi-shield-check"></i></button>
						<button type="button" class="btn btn-ghost btn-xs btn-square access-row-action" data-action="edit" data-mat="${esc(mat)}" title="Editar usuário" aria-label="Editar usuário"><i class="bi bi-pencil-square"></i></button>
						<button type="button" class="btn btn-ghost btn-xs btn-square access-row-action access-row-action--danger" data-action="delete" data-mat="${esc(mat)}" title="Excluir usuário" aria-label="Excluir usuário"><i class="bi bi-trash3"></i></button>
						</div>
					</td>
				</tr>
			`;
		}).join('');
	}

	function renderUserListSummary(payload) {
		const summary = payload.summary || {};
		const total = Number(payload.total || 0);
		const page = Number(payload.page || 1);
		const perPage = Number(payload.per_page || usersState.perPage || 10);
		const pages = Number(payload.pages || 1);
		const start = total ? ((page - 1) * perPage) + 1 : 0;
		const end = total ? Math.min(total, page * perPage) : 0;

		if (userKpiFiltered) userKpiFiltered.textContent = String(summary.filtered || 0);
		if (userKpiTotal) userKpiTotal.textContent = String(summary.total_users || 0);
		if (userKpiSetores) userKpiSetores.textContent = String(summary.setor_count || 0);
		if (userKpiScopes) userKpiScopes.textContent = String(summary.scope_count || 0);
		if (userPageLabel) userPageLabel.textContent = `Mostrando ${start}-${end} de ${total}`;
		if (userPrev) userPrev.disabled = page <= 1;
		if (userNext) userNext.disabled = page >= pages;
	}

	function resetUserDetail() {
		if (userDetailEmpty) userDetailEmpty.classList.remove('hidden');
		if (userDetailContent) userDetailContent.classList.add('hidden');
	}

	function renderUserDetail(payload) {
		if (!userDetailEmpty || !userDetailContent) return;
		const user = payload.user || {};
		const cards = payload.cards || {};
		const groups = payload.groups || [];
		const scope = payload.scope || {};

		userDetailEmpty.classList.add('hidden');
		userDetailContent.classList.remove('hidden');
		if (userDetailName) userDetailName.textContent = user.Nome || '-';
		if (userDetailMeta) {
			userDetailMeta.textContent = [padMatricula(user.Matricula), user.Cargo || '-', user.Setor || '-',
				user.Turno ? `Turno ${user.Turno}` : '', user.Estacao ? `Estação ${user.Estacao}` : ''].filter(Boolean).join(' • ');
		}

		if (userDetailBadges) {
			const badges = [
				{ text: `Matricula ${padMatricula(user.Matricula)}`, cls: 'badge-ghost' },
				{ text: `Setor ${user.Setor || '-'}`, cls: 'badge-info' },
				{ text: `Estação ${user.Estacao || '-'}`, cls: 'badge-warning' },
				{ text: `${cards.global_rules || 0} regra(s) globais`, cls: 'badge-primary' },
				{ text: `Base ${scope.setor || '-'} / ${scope.cargo || '-'}`, cls: 'badge-success' },
				{ text: `${cards.scope_rules || 0} regra(s) base`, cls: 'badge-ghost' },
				{ text: `${cards.user_rules || 0} regra(s) do usuario`, cls: 'badge-ghost' },
			];
			userDetailBadges.innerHTML = badges.map((badge) => `<span class="badge badge-wrap ${badge.cls}">${esc(badge.text)}</span>`).join('');
		}

		if (userDetailKpis) {
			const tiles = [
				['Paginas liberadas', cards.active_pages || 0],
				['Interacoes', cards.interact_pages || 0],
				['Somente visualizar', cards.view_only_pages || 0],
				['Bloqueadas', cards.blocked_pages || 0],
				['Sistemas ativos', cards.systems_with_access || 0],
				['Regras globais', cards.global_rules || 0],
			];
			userDetailKpis.innerHTML = tiles.map((tile) => `
				<article class="qk" data-tone="primary">
					<span class="qk-label">${esc(tile[0])}</span>
					<strong class="qk-value">${esc(tile[1])}</strong>
				</article>
			`).join('');
		}

		if (userDetailSystems) {
			userDetailSystems.innerHTML = groups.length ? groups.map((group) => {
				const totalPages = Number(group.total_pages || 0);
				const activePages = Number(group.active_pages || 0);
				const percent = totalPages ? Math.round((activePages / totalPages) * 100) : 0;
				return `
					<div class="space-y-2">
						<div class="flex items-center justify-between gap-3">
							<div>
								<p class="font-medium">${esc(group.sistema_label || group.sistema || '-')}</p>
								<p class="text-xs text-base-content/60">${activePages}/${totalPages} paginas • ${group.interact_pages || 0} com interacao</p>
							</div>
							<span class="badge badge-ghost badge-wrap">${percent}%</span>
						</div>
						<div class="system-progress"><span style="width:${percent}%"></span></div>
					</div>
				`;
			}).join('') : '<p class="text-sm text-base-content/60">Nenhum sistema liberado para este usuario.</p>';
		}
	}

	async function fetchJson(url, options) {
		const response = await fetch(url, options);
		const payload = await response.json().catch(() => ({}));
		if (!response.ok || !payload.ok) {
			throw new Error(payload.error || 'Falha na requisicao.');
		}
		return payload;
	}

	async function loadCatalog() {
		const payload = await fetchJson('/usuarios/api/catalog');
		catalogState.items = payload.items || [];
		catalogState.filters = payload.filters || catalogState.filters;
		syncFilterOptions(catalogState.filters);
		populateUserSelector();
	}

	async function loadUsersPage() {
		if (!usersTableBody) return;
		usersTableBody.innerHTML = '<tr><td colspan="7" class="text-center py-6"><span class="loading loading-spinner loading-sm"></span></td></tr>';
		const url = new URL('/usuarios/api/list', window.location.origin);
		url.searchParams.set('page', String(usersState.page));
		url.searchParams.set('per_page', String(usersState.perPage));
		if (usersState.q) url.searchParams.set('q', usersState.q);
		if (usersState.setor) url.searchParams.set('setor', usersState.setor);
		if (usersState.estacao) url.searchParams.set('estacao', usersState.estacao);
		if (usersState.cargo) url.searchParams.set('cargo', usersState.cargo);
		if (usersState.turno) url.searchParams.set('turno', usersState.turno);

		try {
			const payload = await fetchJson(url.toString());
			usersState.items = payload.items || [];
			usersState.total = Number(payload.total || 0);
			usersState.pages = Number(payload.pages || 1);
			syncFilterOptions(payload.filters || catalogState.filters);
			renderUsersTable();
			renderUserListSummary(payload);
		} catch (error) {
			usersTableBody.innerHTML = `<tr><td colspan="7" class="text-center text-error py-6">${esc(error.message || 'Erro ao carregar usuarios.')}</td></tr>`;
			if (userPageLabel) userPageLabel.textContent = 'Falha ao carregar';
		}
	}

	async function selectUserSummary(matricula) {
		const normalized = padMatricula(matricula);
		if (!normalized) {
			usersState.selectedMatricula = '';
			resetUserDetail();
			renderUsersTable();
			return;
		}
		usersState.selectedMatricula = normalized;
		renderUsersTable();
		if (userDetailEmpty) userDetailEmpty.classList.add('hidden');
		if (userDetailContent) {
			userDetailContent.classList.remove('hidden');
			if (userDetailName) userDetailName.textContent = 'Carregando...';
		}
		try {
			const payload = await fetchJson(`/usuarios/api/access-summary/${encodeURIComponent(normalized)}`);
			renderUserDetail(payload);
		} catch (_) {
			resetUserDetail();
		}
	}

	function openEditModal(user) {
		if (!editModal || !editCard || !user) return;
		const matricula = padMatricula(user.Matricula);
		editCard.dataset.matricula = matricula;
		if (editTitle) editTitle.textContent = `${matricula} - ${user.Nome || ''}`;
		if (editNome) editNome.value = user.Nome || '';
		fillSelect(editSetor, mergedSetores(), 'Selecione', normalizeUpper(user.Setor));
		fillSelect(editCargo, mergedCargos(), 'Selecione', normalizeUpper(user.Cargo));
		fillSelect(editTurno, TURNO_OPTIONS, 'Não informado', user.Turno || '');
		renderEditEstacoes(user.Estacao, normalizeUpper(user.Setor));
		if (editEmail) editEmail.value = user.Email || '';
		const disable = matricula === '0000000';
		[editNome, editSetor, editCargo, editTurno, editEmail, editSave, editReset].forEach((element) => {
			if (element) element.disabled = disable;
		});
		if (editEstacoes) editEstacoes.querySelectorAll('input').forEach((input) => { input.disabled = disable; });
		if (editStatus) editStatus.textContent = disable ? 'Administrador nao pode ser editado.' : '';
		editModal.classList.remove('hidden');
	}

	function renderEditEstacoes(valorAtual, setor) {
		if (!editEstacoes) return;
		const atuais = String(valorAtual || '').split(',').map(normalizeUpper).filter(Boolean);
		const porSetor = (catalogState.filters && catalogState.filters.estacoes_por_setor) || {};
		const opcoes = (porSetor[setor] || []).slice();
		if (PODE_ATRIBUIR_ADMIN || atuais.includes(ESTACAO_ADMIN)) opcoes.push(ESTACAO_ADMIN);
		if (atuais.includes(ESTACAO_PENDENTE)) opcoes.push(ESTACAO_PENDENTE);
		editEstacoes.innerHTML = opcoes.length ? opcoes.map((value) => `
			<label class="label cursor-pointer gap-2 py-0"><input type="checkbox" class="checkbox checkbox-sm" value="${esc(value)}" ${atuais.includes(value) ? 'checked' : ''}><span class="label-text">${esc(estacaoLabel(value))}</span></label>`).join('')
			: '<span class="text-sm text-base-content/50">Este setor não tem estações.</span>';
	}

	function closeEditModal() {
		if (editModal) editModal.classList.add('hidden');
	}

	async function saveEditModal() {
		const matricula = editCard && editCard.dataset ? editCard.dataset.matricula : '';
		if (!matricula) return;
		const payload = {
			Nome: editNome ? editNome.value.trim() : '',
			Setor: editSetor ? normalizeUpper(editSetor.value) : '',
			Cargo: editCargo ? normalizeUpper(editCargo.value) : '',
		};
		if (editTurno) payload.Turno = editTurno.value || '';
		if (editEstacoes) payload.Estacao = Array.from(editEstacoes.querySelectorAll('input:checked')).map((input) => input.value);
		if (editEmail) payload.Email = editEmail.value.trim();
		if (!payload.Nome) {
			if (editStatus) editStatus.textContent = 'Nome e obrigatorio.';
			return;
		}
		try {
			if (editStatus) editStatus.textContent = 'Salvando...';
			await fetchJson(`/usuarios/api/${encodeURIComponent(matricula)}`, {
				method: 'PUT',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify(payload),
			});
			if (editStatus) editStatus.textContent = 'Usuario atualizado.';
			await loadCatalog();
			await loadUsersPage();
			if (usersState.selectedMatricula === matricula) {
				await selectUserSummary(matricula);
			}
			if (accessState.mode === 'user' && accessUser && accessUser.value === matricula) {
				await loadCurrentAccessTarget();
			}
			closeEditModal();
		} catch (error) {
			if (editStatus) editStatus.textContent = error.message || 'Erro ao atualizar usuario.';
		}
	}

	async function resetPasswordForUser(matricula) {
		if (!matricula) return;
		const padrao = `Caoa${new Date().getFullYear()}@`;
		const pergunta = `Redefinir a senha de ${matricula} para a senha padrão (${padrao})? A senha atual deixa de funcionar.`;
		const confirmed = typeof window.confirmDialog === 'function' ? await window.confirmDialog(pergunta) : false;
		if (!confirmed) return;
		try {
			if (editStatus) editStatus.textContent = 'Resetando senha...';
			const result = await fetchJson(`/usuarios/api/reset-password/${encodeURIComponent(matricula)}`, { method: 'POST' });
			if (editStatus) editStatus.textContent = `Senha redefinida para ${result.temporary_password}. Oriente o usuário a trocá-la em Meu Perfil logo após entrar.`;
			if (typeof window.showToast === 'function') window.showToast('success', `Senha de ${matricula} redefinida para o padrão.`);
		} catch (error) {
			if (editStatus) editStatus.textContent = error.message || 'Erro ao resetar senha.';
		}
	}

	async function deleteUser(matricula) {
		const user = catalogState.items.find((item) => padMatricula(item.Matricula) === padMatricula(matricula));
		if (!user) return;
		if (!(await window.confirmDialog(`Excluir usuario ${user.Nome || ''} (${padMatricula(user.Matricula)})?`))) return;
		try {
			await fetchJson(`/usuarios/api/${encodeURIComponent(padMatricula(matricula))}`, { method: 'DELETE' });
			await loadCatalog();
			if (usersState.selectedMatricula === padMatricula(matricula)) {
				usersState.selectedMatricula = '';
				resetUserDetail();
			}
			if (accessState.mode === 'user' && accessUser && accessUser.value === padMatricula(matricula)) {
				accessUser.value = '';
				await loadCurrentAccessTarget();
			}
			await loadUsersPage();
		} catch (error) {
			window.showToast('error', error.message || 'Erro ao excluir usuário.');
		}
	}

	function accessCheckboxDisabled() {
		return !hasAccessTarget() || accessState.isAdminTarget;
	}

	function syncAccessHeader() {
		const counts = countRules(accessState.rules);
		if (accessKpiEnabled) accessKpiEnabled.textContent = String(counts.enabled);
		if (accessKpiInteract) accessKpiInteract.textContent = String(counts.interact);
		if (accessKpiRules) accessKpiRules.textContent = String(counts.rules);
		if (accessKpiSystems) accessKpiSystems.textContent = `${counts.systems} sistema(s) com cobertura.`;

		let title = 'Nenhum selecionado';
		let subtitle = 'Selecione uma política para configurar.';
		if (accessState.mode === 'global') {
			title = 'Todos os usuários';
			subtitle = 'Base corporativa aplicada independentemente de setor, cargo e estação.';
		} else if (accessState.mode === 'scope') {
			const setor = normalizeUpper(scopeSetor && scopeSetor.value);
			const cargo = normalizeUpper(scopeCargo && scopeCargo.value);
			if (setor) {
				title = cargo ? `${setor} / ${cargo}` : `${setor} (todos os cargos)`;
				subtitle = cargo ? 'Esta e a base herdada por todo usuario deste setor e cargo.' : 'Esta e a base herdada por todo usuario deste setor.';
			}
			} else if (accessState.mode === 'estacao') {
			const estacao = normalizeUpper(estacaoSelect && estacaoSelect.value);
			if (estacao) {
				title = `Estação ${estacao}`;
				subtitle = estacao === ESTACAO_ADMIN
					? 'A estação ADMINISTRADOR possui acesso total e nao exige regra salva.'
					: 'Paginas liberadas a todo usuario com esta estacao, somadas as do setor, cargo e individuais.';
			}
			} else if (accessState.mode === 'cargo') {
			const cargo = normalizeUpper(cargoSelect && cargoSelect.value);
			if (cargo) {
				title = `Cargo ${cargo}`;
				subtitle = 'Páginas liberadas a todo usuário com este cargo, somadas às do setor, estações e individuais.';
			}
		} else {
			const user = currentAccessUser();
			if (user) {
				title = `${padMatricula(user.Matricula)} - ${user.Nome || ''}`;
				subtitle = `Desvio individual sobre a base ${user.Setor || '-'} / ${user.Cargo || '-'}.`;
			}
		}
		if (targetTitle) targetTitle.textContent = title;
		if (targetSubtitle) targetSubtitle.textContent = subtitle;
		renderAccessResolutionNote();
		if (accessSave) accessSave.disabled = accessCheckboxDisabled();
		if (accessReset) accessReset.disabled = accessCheckboxDisabled();
		if (adminAlert) {
			const alertBody = adminAlert.querySelector('div');
			adminAlert.classList.toggle('hidden', !accessState.isAdminTarget);
			if (alertBody && accessState.isAdminTarget) {
				alertBody.innerHTML = accessState.mode === 'scope'
					? '<span class="font-semibold">Escopo administrativo</span><span class="text-sm block">O nível Administrador possui acesso total e não precisa de regra base manual.</span>'
					: '<span class="font-semibold">Administrador</span><span class="text-sm block">Matrícula 0000000 possui acesso total e não precisa de exceção adicional.</span>';
			}
		}
	}

	function ensureAccessSelectionDefaults() {
		if (!accessState.selectedSistema && ACCESS_DATA[0]) {
			accessState.selectedSistema = ACCESS_DATA[0].sistema;
		}
		const system = ACCESS_DATA.find((item) => item.sistema === accessState.selectedSistema);
		if (!system) {
			accessState.selectedSubmenu = '';
			return;
		}
		if (!system.menus.find((item) => item.menu === accessState.selectedSubmenu)) {
			accessState.selectedSubmenu = system.menus[0] ? system.menus[0].menu : '';
		}
	}

	function renderAccessMenus() {
		if (!menusTableBody) return;
		const disabled = accessCheckboxDisabled() ? 'disabled' : '';
		menusTableBody.innerHTML = ACCESS_DATA.map((system) => {
			const state = systemRuleState(accessState.rules, system.sistema);
			const active = accessState.selectedSistema === system.sistema;
			return `
				<tr>
					<td>
						<div class="flex flex-col gap-1">
							<span class="${active ? 'font-semibold text-primary' : 'font-semibold'}">${esc(system.label || system.sistema)}</span>
							<span class="text-xs text-base-content/60">${state.viewCount}/${state.total} paginas visiveis • ${state.interactCount} com interacao</span>
						</div>
					</td>
					<td class="text-center"><input type="checkbox" class="checkbox" data-level="menu" data-role="view" data-sistema="${esc(system.sistema)}" ${state.viewAll ? 'checked' : ''} ${disabled}></td>
					<td class="text-center"><input type="checkbox" class="checkbox" data-level="menu" data-role="interact" data-sistema="${esc(system.sistema)}" ${state.interactAll ? 'checked' : ''} ${disabled}></td>
					<td class="text-right"><button type="button" class="btn btn-ghost btn-xs" data-select-sistema="${esc(system.sistema)}">Abrir submenus</button></td>
				</tr>
			`;
		}).join('') || '<tr><td colspan="4">Nenhum sistema configurado.</td></tr>';

		ACCESS_DATA.forEach((system) => {
			const state = systemRuleState(accessState.rules, system.sistema);
			const viewEl = menusTableBody.querySelector(`input[data-level="menu"][data-role="view"][data-sistema="${CSS.escape(system.sistema)}"]`);
			const interactEl = menusTableBody.querySelector(`input[data-level="menu"][data-role="interact"][data-sistema="${CSS.escape(system.sistema)}"]`);
			if (viewEl) viewEl.indeterminate = state.viewAny && !state.viewAll;
			if (interactEl) interactEl.indeterminate = state.interactAny && !state.interactAll;
		});
	}

	function renderAccessSubmenus() {
		if (!submenusTableBody) return;
		ensureAccessSelectionDefaults();
		const system = ACCESS_DATA.find((item) => item.sistema === accessState.selectedSistema);
		if (!system) {
			submenusTableBody.innerHTML = '<tr><td colspan="4">Escolha um menu primeiro.</td></tr>';
			return;
		}
		const disabled = accessCheckboxDisabled() ? 'disabled' : '';
		submenusTableBody.innerHTML = system.menus.map((menu) => {
			const state = submenuRuleState(accessState.rules, system.sistema, menu.menu);
			const active = accessState.selectedSubmenu === menu.menu;
			return `
				<tr>
					<td>
						<div class="flex flex-col gap-1">
							<span class="${active ? 'font-semibold text-primary' : 'font-semibold'}">${esc(menu.menu)}</span>
							<span class="text-xs text-base-content/60">${state.viewCount}/${state.total} paginas visiveis • ${state.interactCount} com interacao</span>
						</div>
					</td>
					<td class="text-center"><input type="checkbox" class="checkbox" data-level="submenu" data-role="view" data-sistema="${esc(system.sistema)}" data-menu="${esc(menu.menu)}" ${state.viewAll ? 'checked' : ''} ${disabled}></td>
					<td class="text-center"><input type="checkbox" class="checkbox" data-level="submenu" data-role="interact" data-sistema="${esc(system.sistema)}" data-menu="${esc(menu.menu)}" ${state.interactAll ? 'checked' : ''} ${disabled}></td>
					<td class="text-right"><button type="button" class="btn btn-ghost btn-xs" data-select-menu="${esc(menu.menu)}">Abrir paginas</button></td>
				</tr>
			`;
		}).join('') || '<tr><td colspan="4">Nenhum submenu disponivel.</td></tr>';

		system.menus.forEach((menu) => {
			const state = submenuRuleState(accessState.rules, system.sistema, menu.menu);
			const viewEl = submenusTableBody.querySelector(`input[data-level="submenu"][data-role="view"][data-menu="${CSS.escape(menu.menu)}"]`);
			const interactEl = submenusTableBody.querySelector(`input[data-level="submenu"][data-role="interact"][data-menu="${CSS.escape(menu.menu)}"]`);
			if (viewEl) viewEl.indeterminate = state.viewAny && !state.viewAll;
			if (interactEl) interactEl.indeterminate = state.interactAny && !state.interactAll;
		});
	}

	function renderAccessPages() {
		if (!pagesTableBody) return;
		ensureAccessSelectionDefaults();
		const system = ACCESS_DATA.find((item) => item.sistema === accessState.selectedSistema);
		const menu = system ? system.menus.find((item) => item.menu === accessState.selectedSubmenu) : null;
		if (!system || !menu) {
			pagesTableBody.innerHTML = '<tr><td colspan="3">Selecione um submenu.</td></tr>';
			return;
		}
		const disabled = accessCheckboxDisabled() ? 'disabled' : '';
		pagesTableBody.innerHTML = menu.paginas.map((pagina) => {
			const entry = ensureRuleEntry(accessState.rules, system.sistema, menu.menu, pagina);
			return `
				<tr>
					<td>
						<div class="flex flex-col gap-1">
							<span class="font-medium">${esc(pagina)}</span>
							<span class="text-xs text-base-content/60">${esc(system.label || system.sistema)} • ${esc(menu.menu)}</span>
						</div>
					</td>
					<td class="text-center"><input type="checkbox" class="checkbox" data-level="pagina" data-role="view" data-sistema="${esc(system.sistema)}" data-menu="${esc(menu.menu)}" data-pagina="${esc(pagina)}" ${entry.visualizar ? 'checked' : ''} ${disabled}></td>
					<td class="text-center"><input type="checkbox" class="checkbox" data-level="pagina" data-role="interact" data-sistema="${esc(system.sistema)}" data-menu="${esc(menu.menu)}" data-pagina="${esc(pagina)}" ${entry.interagir ? 'checked' : ''} ${disabled}></td>
				</tr>
			`;
		}).join('') || '<tr><td colspan="3">Nenhuma pagina configurada.</td></tr>';
	}

	function renderAccessTables() {
		ensureAccessSelectionDefaults();
		if (systemPicker) {
			systemPicker.innerHTML = ACCESS_DATA.map((system) => `<option value="${esc(system.sistema)}">${esc(system.label || system.sistema)}</option>`).join('');
			systemPicker.value = accessState.selectedSistema;
		}
		const selectedSystem = ACCESS_DATA.find((system) => system.sistema === accessState.selectedSistema);
		if (menuPicker) {
			menuPicker.innerHTML = (selectedSystem?.menus || []).map((menu) => `<option value="${esc(menu.menu)}">${esc(menu.menu)}</option>`).join('');
			menuPicker.value = accessState.selectedSubmenu;
		}
		syncAccessHeader();
		renderAccessMenus();
		renderAccessSubmenus();
		renderAccessPages();
		document.querySelectorAll('.access-editor input[type="checkbox"]').forEach((input) => {
			const name = input.closest('tr')?.cells[0]?.textContent.trim() || '';
			input.setAttribute('aria-label', `${input.dataset.role === 'interact' ? 'Interagir' : 'Visualizar'}: ${name}`);
		});
		filterPermissionPages();
	}
	function filterPermissionPages() {
		const query = normalizeLower(pageSearch?.value || '');
		pagesTableBody?.querySelectorAll('tr').forEach((row) => { row.hidden = !!query && !normalizeLower(row.cells[0]?.textContent || '').includes(query); });
		const empty = document.getElementById('acs-page-empty');
		if (empty) empty.classList.toggle('hidden', !query || [...(pagesTableBody?.querySelectorAll('tr') || [])].some((row) => !row.hidden));
	}

	async function loadCurrentAccessTarget() {
		accessState.isAdminTarget = false;

		if (!hasAccessTarget()) {
			accessState.rules = emptyRuleState();
			renderAccessTables();
			setAccessStatus(accessState.mode === 'scope' ? 'Selecione setor, cargo ou estação para configurar a base herdada.' : accessState.mode === 'estacao' ? 'Selecione uma estação para configurar as permissões dela.' : accessState.mode === 'cargo' ? 'Selecione um cargo para configurar as permissões dele.' : 'Selecione um usuario para configurar excecoes individuais.');
			return;
		}

		if (accessState.mode === 'global') {
			try {
				setAccessStatus('Carregando a política global...');
				const payload = await fetchJson('/usuarios/api/access-global');
				accessState.rules = buildRuleState(payload.items || []);
				if (globalIndicator) {
					globalIndicator.innerHTML = `<i class="bi bi-globe2"></i> ${payload.items.length} página(s) globais`;
				}
				renderAccessTables();
				setAccessStatus('Acesso Global carregado.');
			} catch (error) {
				accessState.rules = emptyRuleState();
				renderAccessTables();
				setAccessStatus(error.message || 'Erro ao carregar o Acesso Global.');
			}
			return;
		}

		if (accessState.mode === 'scope') {
			const setor = normalizeUpper(scopeSetor && scopeSetor.value);
			const cargo = normalizeUpper(scopeCargo && scopeCargo.value);
			try {
				setAccessStatus('Carregando base herdada do escopo...');
				const url = new URL('/usuarios/api/access-scope', window.location.origin);
				url.searchParams.set('setor', setor);
				url.searchParams.set('cargo', cargo);
				const payload = await fetchJson(url.toString());
				accessState.rules = buildRuleState(payload.items || []);
				renderAccessTables();
				setAccessStatus('Base herdada do escopo carregada.');
			} catch (error) {
				accessState.rules = emptyRuleState();
				renderAccessTables();
				setAccessStatus(error.message || 'Erro ao carregar a base do escopo.');
			}
			return;
		}

		if (accessState.mode === 'estacao') {
			const estacao = normalizeUpper(estacaoSelect && estacaoSelect.value);
			if (estacao === ESTACAO_ADMIN) {
				accessState.isAdminTarget = true;
				accessState.rules = buildFullRuleState();
				renderAccessTables();
				setAccessStatus('A estação ADMINISTRADOR possui acesso total e nao exige configuracao manual.');
				return;
			}
			try {
				setAccessStatus('Carregando permissões da estação...');
				const payload = await fetchJson(`/usuarios/api/access-estacao/${encodeURIComponent(estacao)}`);
				accessState.rules = buildRuleState(payload.items || []);
				renderAccessTables();
				setAccessStatus('Permissões da estação carregadas.');
			} catch (error) {
				accessState.rules = emptyRuleState();
				renderAccessTables();
				setAccessStatus(error.message || 'Erro ao carregar as permissões da estação.');
			}
			return;
		}

		if (accessState.mode === 'cargo') {
			const cargo = normalizeUpper(cargoSelect && cargoSelect.value);
			try {
				setAccessStatus('Carregando permissões do cargo...');
				const payload = await fetchJson(`/usuarios/api/access-cargo/${encodeURIComponent(cargo)}`);
				accessState.rules = buildRuleState(payload.items || []);
				renderAccessTables();
				setAccessStatus('Permissões do cargo carregadas.');
			} catch (error) {
				accessState.rules = emptyRuleState();
				renderAccessTables();
				setAccessStatus(error.message || 'Erro ao carregar as permissões do cargo.');
			}
			return;
		}

		const user = currentAccessUser();
		if (!user) {
			accessState.rules = emptyRuleState();
			renderAccessTables();
			setAccessStatus('Selecione um usuario valido.');
			return;
		}
		if (padMatricula(user.Matricula) === '0000000') {
			accessState.isAdminTarget = true;
			accessState.rules = buildFullRuleState();
			renderAccessTables();
			setAccessStatus('Administrador possui acesso total e nao usa excecoes individuais.');
			return;
		}

		try {
			setAccessStatus('Carregando excecoes individuais do usuario...');
			const payload = await fetchJson(`/usuarios/api/access/${encodeURIComponent(padMatricula(user.Matricula))}`);
			accessState.isAdminTarget = !!payload.admin;
			accessState.rules = accessState.isAdminTarget ? buildFullRuleState() : buildRuleState(payload.items || []);
			renderAccessTables();
			setAccessStatus(accessState.isAdminTarget ? 'Usuario administrador com acesso total.' : 'Excecoes individuais carregadas.');
		} catch (error) {
			accessState.rules = emptyRuleState();
			renderAccessTables();
			setAccessStatus(error.message || 'Erro ao carregar excecoes individuais do usuario.');
		}
	}

	function applySystemToggle(sistemaKey, role, checked) {
		const system = ACCESS_DATA.find((item) => item.sistema === sistemaKey);
		if (!system) return;
		system.menus.forEach((menu) => {
			menu.paginas.forEach((pagina) => {
				const entry = ensureRuleEntry(accessState.rules, sistemaKey, menu.menu, pagina);
				if (role === 'interact') {
					entry.interagir = checked;
					if (checked) entry.visualizar = true;
				} else {
					entry.visualizar = checked;
					if (!checked) entry.interagir = false;
				}
			});
		});
	}

	function applySubmenuToggle(sistemaKey, menuKey, role, checked) {
		const system = ACCESS_DATA.find((item) => item.sistema === sistemaKey);
		const menu = system ? system.menus.find((item) => item.menu === menuKey) : null;
		if (!menu) return;
		menu.paginas.forEach((pagina) => {
			const entry = ensureRuleEntry(accessState.rules, sistemaKey, menuKey, pagina);
			if (role === 'interact') {
				entry.interagir = checked;
				if (checked) entry.visualizar = true;
			} else {
				entry.visualizar = checked;
				if (!checked) entry.interagir = false;
			}
		});
	}

	function applyPageToggle(sistemaKey, menuKey, paginaKey, role, checked) {
		const entry = ensureRuleEntry(accessState.rules, sistemaKey, menuKey, paginaKey);
		if (role === 'interact') {
			entry.interagir = checked;
			if (checked) entry.visualizar = true;
		} else {
			entry.visualizar = checked;
			if (!checked) entry.interagir = false;
		}
	}

	async function saveCurrentAccessTarget() {
		if (accessCheckboxDisabled()) return;
		const payload = { items: collectRuleItems(accessState.rules) };
		try {
			setAccessStatus('Salvando acessos...');
			if (accessState.mode === 'global') {
				await fetchJson('/usuarios/api/access-global', {
					method: 'POST',
					headers: { 'Content-Type': 'application/json' },
					body: JSON.stringify(payload),
				});
				if (globalIndicator) {
					globalIndicator.innerHTML = `<i class="bi bi-globe2"></i> ${payload.items.length} página(s) globais`;
				}
				setAccessStatus('Acesso Global salvo e aplicado a todos os usuários.');
			} else if (accessState.mode === 'scope') {
				payload.setor = normalizeUpper(scopeSetor && scopeSetor.value);
				payload.cargo = normalizeUpper(scopeCargo && scopeCargo.value);
				await fetchJson('/usuarios/api/access-scope', {
					method: 'POST',
					headers: { 'Content-Type': 'application/json' },
					body: JSON.stringify(payload),
				});
				setAccessStatus('Base herdada do escopo salva com sucesso.');
			} else if (accessState.mode === 'estacao') {
				const estacao = normalizeUpper(estacaoSelect && estacaoSelect.value);
				await fetchJson(`/usuarios/api/access-estacao/${encodeURIComponent(estacao)}`, {
					method: 'POST',
					headers: { 'Content-Type': 'application/json' },
					body: JSON.stringify(payload),
				});
				setAccessStatus('Permissões da estação salvas com sucesso.');
			} else if (accessState.mode === 'cargo') {
				const cargo = normalizeUpper(cargoSelect && cargoSelect.value);
				await fetchJson(`/usuarios/api/access-cargo/${encodeURIComponent(cargo)}`, {
					method: 'POST',
					headers: { 'Content-Type': 'application/json' },
					body: JSON.stringify(payload),
				});
				setAccessStatus('Permissões do cargo salvas com sucesso.');
			} else {
				const user = currentAccessUser();
				if (!user) return;
				await fetchJson(`/usuarios/api/access/${encodeURIComponent(padMatricula(user.Matricula))}`, {
					method: 'POST',
					headers: { 'Content-Type': 'application/json' },
					body: JSON.stringify(payload),
				});
				setAccessStatus('Excecoes individuais salvas com sucesso.');
				if (usersState.selectedMatricula === padMatricula(user.Matricula)) {
					await selectUserSummary(user.Matricula);
				}
			}
		} catch (error) {
			setAccessStatus(error.message || 'Erro ao salvar acessos.');
		}
	}

	function resetCurrentAccessTarget() {
		if (accessCheckboxDisabled()) return;
		accessState.rules = emptyRuleState();
		renderAccessTables();
		if (accessState.mode === 'global') {
			setAccessStatus('Acesso Global limpo localmente. Clique em salvar para aplicar a alteração.');
		} else {
			setAccessStatus(accessState.mode === 'scope' ? 'Base herdada limpa localmente. Clique em salvar para aplicar.' : accessState.mode === 'cargo' ? 'Permissões do cargo limpas localmente. Clique em salvar para aplicar.' : 'Excecoes individuais limpas localmente. Clique em salvar para aplicar.');
		}
	}

	function handleUserTableClick(event) {
		const button = event.target.closest('button[data-action]');
		if (button) {
			const matricula = padMatricula(button.dataset.mat);
			const action = button.dataset.action;
			if (action === 'edit') {
				const user = catalogState.items.find((item) => padMatricula(item.Matricula) === matricula);
				openEditModal(user);
			}
			if (action === 'delete') {
				deleteUser(matricula);
			}
			if (action === 'access') {
				showMainTab('acessos');
				showAccessMode('user');
				if (accessUser) accessUser.value = matricula;
				loadCurrentAccessTarget();
			}
			return;
		}

		const row = event.target.closest('tr[data-select-user]');
		if (!row) return;
		selectUserSummary(row.dataset.selectUser || '');
	}

	mainTabs.forEach((tab) => tab.addEventListener('click', () => showMainTab(tab.dataset.tab || 'usuarios')));
	[mainTabs, modeTabs].forEach((tabs) => tabs.forEach((tab, index) => tab.addEventListener('keydown', (event) => {
		let next;
		if (event.key === 'ArrowRight') next = (index + 1) % tabs.length;
		if (event.key === 'ArrowLeft') next = (index + tabs.length - 1) % tabs.length;
		if (event.key === 'Home') next = 0;
		if (event.key === 'End') next = tabs.length - 1;
		if (next === undefined) return;
		event.preventDefault();
		tabs[next].click(); tabs[next].focus();
	})));
	systemPicker?.addEventListener('change', () => { accessState.selectedSistema = systemPicker.value; accessState.selectedSubmenu = ''; if (pageSearch) pageSearch.value = ''; renderAccessTables(); });
	menuPicker?.addEventListener('change', () => { accessState.selectedSubmenu = menuPicker.value; if (pageSearch) pageSearch.value = ''; renderAccessTables(); });
	pageSearch?.addEventListener('input', filterPermissionPages);
	individualSearch?.addEventListener('input', populateUserSelector);
	document.getElementById('usu-detail-configure')?.addEventListener('click', () => {
		if (!usersState.selectedMatricula) return;
		showMainTab('acessos');
		if (accessUser) accessUser.value = usersState.selectedMatricula;
		showAccessMode('user');
	});
	modeTabs.forEach((tab) => tab.addEventListener('click', () => showAccessMode(tab.dataset.mode || 'grupo')));
	stepTabs.forEach((tab) => tab.addEventListener('click', () => showStep(tab.dataset.step || 'menus')));

	if (usersTable) usersTable.addEventListener('click', handleUserTableClick);
	if (userSearch) {
		userSearch.addEventListener('input', () => {
			usersState.q = userSearch.value.trim();
			usersState.page = 1;
			clearTimeout(searchTimer);
			searchTimer = setTimeout(loadUsersPage, 250);
		});
	}
	if (userSetor) {
		userSetor.addEventListener('change', () => {
			usersState.setor = userSetor.value;
			usersState.page = 1;
			loadUsersPage();
		});
	}
	if (userEstacao) {
		userEstacao.addEventListener('change', () => {
			usersState.estacao = userEstacao.value;
			usersState.page = 1;
			loadUsersPage();
		});
	}
	if (userCargo) {
		userCargo.addEventListener('change', () => {
			usersState.cargo = userCargo.value;
			usersState.page = 1;
			loadUsersPage();
		});
	}
	if (userTurno) {
		userTurno.addEventListener('change', () => {
			usersState.turno = userTurno.value;
			usersState.page = 1;
			loadUsersPage();
		});
	}
	if (userPageSize) {
		userPageSize.addEventListener('change', () => {
			usersState.perPage = parseInt(userPageSize.value || '10', 10);
			usersState.page = 1;
			loadUsersPage();
		});
	}
	if (userPrev) {
		userPrev.addEventListener('click', () => {
			if (usersState.page <= 1) return;
			usersState.page -= 1;
			loadUsersPage();
		});
	}
	if (userNext) {
		userNext.addEventListener('click', () => {
			if (usersState.page >= usersState.pages) return;
			usersState.page += 1;
			loadUsersPage();
		});
	}

	if (editSave) editSave.addEventListener('click', saveEditModal);
	if (editReset) editReset.addEventListener('click', () => resetPasswordForUser(editCard && editCard.dataset ? editCard.dataset.matricula : ''));
	if (editClose) editClose.addEventListener('click', closeEditModal);
	if (editCancel) editCancel.addEventListener('click', closeEditModal);
	if (editModal) {
		editModal.addEventListener('click', (event) => {
			if (event.target === editModal) closeEditModal();
		});
	}

	if (scopeSetor) scopeSetor.addEventListener('change', () => onGrupoChange('setor'));
	if (scopeCargo) scopeCargo.addEventListener('change', () => onGrupoChange('cargo'));
	if (estacaoSelect) estacaoSelect.addEventListener('change', () => onGrupoChange('estacao'));
	if (editSetor) editSetor.addEventListener('change', () => renderEditEstacoes(Array.from((editEstacoes && editEstacoes.querySelectorAll('input:checked')) || []).map((input) => input.value).join(','), normalizeUpper(editSetor.value)));
if (accessUser) accessUser.addEventListener('change', () => loadCurrentAccessTarget());
	if (accessSave) accessSave.addEventListener('click', saveCurrentAccessTarget);
	if (accessReset) accessReset.addEventListener('click', resetCurrentAccessTarget);

	if (menusTableBody) {
		menusTableBody.addEventListener('click', (event) => {
			const button = event.target.closest('button[data-select-sistema]');
			if (!button) return;
			accessState.selectedSistema = button.dataset.selectSistema || '';
			accessState.selectedSubmenu = '';
			renderAccessTables();
			showStep('submenus');
		});
		menusTableBody.addEventListener('change', (event) => {
			const checkbox = event.target.closest('input[data-level="menu"]');
			if (!checkbox) return;
			applySystemToggle(checkbox.dataset.sistema || '', checkbox.dataset.role || 'view', checkbox.checked);
			renderAccessTables();
		});
	}

	if (submenusTableBody) {
		submenusTableBody.addEventListener('click', (event) => {
			const button = event.target.closest('button[data-select-menu]');
			if (!button) return;
			accessState.selectedSubmenu = button.dataset.selectMenu || '';
			renderAccessTables();
			showStep('paginas');
		});
		submenusTableBody.addEventListener('change', (event) => {
			const checkbox = event.target.closest('input[data-level="submenu"]');
			if (!checkbox) return;
			applySubmenuToggle(checkbox.dataset.sistema || '', checkbox.dataset.menu || '', checkbox.dataset.role || 'view', checkbox.checked);
			renderAccessTables();
		});
	}

	if (pagesTableBody) {
		pagesTableBody.addEventListener('change', (event) => {
			const checkbox = event.target.closest('input[data-level="pagina"]');
			if (!checkbox) return;
			applyPageToggle(checkbox.dataset.sistema || '', checkbox.dataset.menu || '', checkbox.dataset.pagina || '', checkbox.dataset.role || 'view', checkbox.checked);
			renderAccessTables();
		});
	}

	showMainTab('usuarios');
	showStep('menus');
	resetUserDetail();
	setAccessStatus('Carregando a política global...');
	showAccessMode('global');

	Promise.all([loadCatalog(), loadUsersPage()]).catch(() => {
		setAccessStatus('Falha ao carregar dados iniciais de usuarios e acessos.');
	});
});
