"use strict";(()=>{function Qe(b){b&&b.classList.remove("hidden")}function Ne(b){b&&b.classList.add("hidden")}(function(){let b=document.getElementById("sqe-id-root");if(!b)return;(document.getElementById("screens-host")||b).insertAdjacentHTML("beforeend",`
  <!-- Tela: Registro (escolha do tipo) -->
  <section id="screen-registro" class="hidden">
    <div class="flex items-center gap-2 mb-3">
      <h2 class="text-lg font-semibold">Registro</h2>
    </div>
    <div class="flex flex-wrap justify-center gap-4">
      <button class="card bg-base-200 hover:bg-base-300 transition p-6 text-center js-go-reposicao w-80">
        <div class="text-xl font-bold mb-1">Reposi\xE7\xE3o</div>
        <div class="text-sm opacity-80">Abrir fluxo por marca \u2192 modelo \u2192 vers\xE3o</div>
      </button>
      <button class="card bg-base-200 hover:bg-base-300 transition p-6 text-center js-go-melhoria w-80">
        <div class="text-xl font-bold mb-1">Melhoria</div>
        <div class="text-sm opacity-80">Mesmo fluxo de gera\xE7\xE3o de ID</div>
      </button>
      <button class="card bg-base-200 hover:bg-base-300 transition p-6 text-center js-go-subparte w-80">
        <div class="text-xl font-bold mb-1">Sub-Parte</div>
        <div class="text-sm opacity-80">Segue igual at\xE9 sele\xE7\xE3o da pe\xE7a</div>
      </button>
    </div>
  </section>

  <!-- Tela: Reposi\xE7\xE3o \u2192 Marcas -->
  <section id="screen-repo-brands" class="hidden">
    <div class="flex items-center gap-2 mb-4 justify-center text-center">
      <button class="btn btn-ghost btn-sm js-back"><span class="material-icons">arrow_back</span></button>
      <h2 class="text-lg font-semibold">Selecione a marca</h2>
    </div>
    <div class="grid grid-cols-2 md:grid-cols-3 gap-4 place-items-center mb-4">
      <button type="button" class="brand-card js-marca" data-marca="chery">
        <img src="https://logos-world.net/wp-content/uploads/2021/09/Chery-Logo.png" class="h-16 object-contain" alt="Chery"/>
      </button>
      <button type="button" class="brand-card js-marca" data-marca="hyundai">
        <img src="https://upload.wikimedia.org/wikipedia/commons/4/44/Hyundai_Motor_Company_logo.svg" class="h-14 object-contain" alt="Hyundai"/>
      </button>
      <button type="button" class="brand-card js-marca hidden md:flex" data-marca="changan">
        <img src="https://cdn.worldvectorlogo.com/logos/changan-automobile-logo.svg" class="h-14 object-contain" alt="Changan"/>
      </button>
    </div>
    <div class="text-center">
      <button type="button" class="btn btn-outline btn-sm" id="btn-pn-nao-cadastrado">PN N\xE3o Cadastrado</button>
    </div>
  </section>

  <!-- Tela: Modelos -->
  <section id="screen-modelos" class="hidden">
    <div class="flex items-center gap-2 mb-3 justify-center text-center">
      <button class="btn btn-ghost btn-sm js-back"><span class="material-icons">arrow_back</span></button>
      <img id="logo-marca" src="" alt="logo" class="h-8 object-contain"/>
      <h2 class="text-lg font-semibold" id="lbl-marca"></h2>
    </div>
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6" id="lista-modelos"></div>
  </section>

  <!-- Tela: Vers\xF5es -->
  <section id="screen-versoes" class="hidden">
    <div class="flex items-center gap-2 mb-3 justify-center text-center">
      <button class="btn btn-ghost btn-sm js-back"><span class="material-icons">arrow_back</span></button>
      <h2 class="text-lg font-semibold">Vers\xF5es de <span id="lbl-modelo"></span></h2>
    </div>
    <div class="relative rounded-xl overflow-hidden shadow">
      <img id="hero-versoes" src="https://amazonasatual.com.br/wp-content/uploads/2022/05/Caoa-Chery-linha-de-producao-na-fabrica.jpg" class="w-full h-56 md:h-72 object-cover" alt="Interior"/>
      <div id="lista-versoes" class="static mt-4 flex flex-wrap justify-center gap-2 md:absolute md:mt-0 md:flex-col md:gap-2 md:right-3 md:top-1/2 md:-translate-y-1/2"></div>
    </div>
  </section>

  <!-- Tela: Reposi\xE7\xE3o \u2192 Pe\xE7as (lista do job selecionado) -->
  <section id="screen-pecas" class="hidden">
    <div class="flex items-center gap-2 mb-3">
      <button class="btn btn-ghost btn-sm js-back"><span class="material-icons">arrow_back</span></button>
      <h2 class="text-lg font-semibold">Itens de busca</h2>
    </div>
    <div class="mb-3 flex items-center gap-2">
      <input id="busca-pecas" type="text" class="input input-bordered w-full max-w-xl" placeholder="Buscar por PN, descri\xE7\xE3o\u2026"/>
      <span class="badge" id="badge-context"></span>
    </div>
    <div id="lista-pecas" class="space-y-3"></div>
    <div class="mt-3 flex justify-center gap-2">
      <button class="btn btn-sm" id="btn-prev-page">Anterior</button>
      <span class="text-sm opacity-80" id="lbl-paginacao"></span>
      <button class="btn btn-sm" id="btn-next-page">Pr\xF3xima</button>
    </div>
  </section>

  <!-- Tela: Form Reposi\xE7\xE3o -->
  <section id="screen-form" class="hidden">
    <div class="flex items-center gap-2 mb-4">
      <button class="btn btn-ghost btn-sm js-back"><span class="material-icons">arrow_back</span></button>
      <h2 class="text-lg font-semibold">Registro de Reclama\xE7\xE3o</h2>
    </div>
    <form id="form-reclamacao" class="space-y-4">
      <div class="grid grid-cols-1 md:grid-cols-4 gap-4">
        <label class="form-control w-full"><div class="label"><span class="label-text">Data</span></div><input id="frm-data" type="text" class="input input-bordered w-full" disabled></label>
        <label class="form-control w-full"><div class="label"><span class="label-text">Colaborador</span></div><input id="frm-colaborador" type="text" class="input input-bordered w-full" disabled></label>
        <label class="form-control w-full"><div class="label"><span class="label-text">Fornecedor?</span></div><input id="frm-fornecedor" type="text" class="input input-bordered w-full" disabled></label>
        <label class="form-control w-full"><div class="label"><span class="label-text">Modelo</span></div><input id="frm-modelo" type="text" class="input input-bordered w-full" disabled></label>
      </div>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <label class="form-control w-full"><div class="label"><span class="label-text">Part Number</span></div><input id="frm-pn" type="text" class="input input-bordered w-full" disabled></label>
        <label class="form-control w-full"><div class="label"><span class="label-text">Part Name</span></div><input id="frm-partname" type="text" class="input input-bordered w-full" disabled></label>
      </div>
      <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
        <label class="form-control w-full"><div class="label"><span class="label-text">Quantidade</span></div><input id="frm-quantidade" type="number" min="1" step="1" class="input input-bordered w-full" placeholder="Digite a quantidade"></label>
        <label class="form-control w-full"><div class="label"><span class="label-text">Lote</span></div><input id="frm-lote" type="text" class="input input-bordered w-full" placeholder="Informe o lote"></label>
        <label class="form-control w-full"><div class="label"><span class="label-text">Case</span></div><input id="frm-case" type="text" class="input input-bordered w-full" placeholder="N\xFAmero do case (opcional)"></label>
      </div>
      <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
        <label class="form-control w-full">
          <div class="label"><span class="label-text">Onde encontrou? <span class="text-error">*</span></span></div>
          <select id="frm-onde-encontrou" class="select select-bordered w-full">
            <option value="" selected>Selecione o local</option>
            <option value="BODY SHOP">BODY SHOP</option>
            <option value="PAINT SHOP">PAINT SHOP</option>
            <option value="SMALL PARTS">SMALL PARTS</option>
            <option value="F. ASSEMBLY">F. ASSEMBLY</option>
            <option value="FAI">FAI</option>
            <option value="WH180">WH180</option>
            <option value="WH01">WH01</option>
            <option value="PD 11">PD 11</option>
            <option value="RGLOG">RGLOG</option>
            <option value="PDI">PDI</option>
            <option value="DOOWON">DOOWON</option>
          </select>
        </label>
        <label class="form-control w-full">
          <div class="label"><span class="label-text">Grupo de falha <span class="text-error">*</span></span></div>
          <select id="frm-grupo-falha" class="select select-bordered w-full">
            <option value="" selected>Selecione o grupo</option>
            <option value="APAR\xCANCIA">APAR\xCANCIA</option>
            <option value="FUNCIONAL">FUNCIONAL</option>
            <option value="MONTABILIDADE">MONTABILIDADE</option>
          </select>
        </label>
        <label class="form-control w-full">
          <div class="label"><span class="label-text">Modo de falha <span class="text-error">*</span></span></div>
          <select id="frm-modo-falha" class="select select-bordered w-full">
            <option value="" selected>Selecione o modo</option>
          </select>
        </label>
      </div>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div id="grp-onde-problema" class="space-y-2">
          <div class="label"><span class="label-text">Onde foi encontrado o problema? <span class="text-error">*</span></span></div>
          <div class="form-control"><label class="label cursor-pointer justify-start gap-3"><input type="radio" name="onde-problema" value="embalagem" class="radio radio-sm"> <span class="label-text">Na Embalagem</span></label></div>
          <div class="form-control"><label class="label cursor-pointer justify-start gap-3"><input type="radio" name="onde-problema" value="processo" class="radio radio-sm"> <span class="label-text">No Processo</span></label></div>
          <div class="form-control"><label class="label cursor-pointer justify-start gap-3"><input type="radio" name="onde-problema" value="inspecao" class="radio radio-sm"> <span class="label-text">Durante a Inspe\xE7\xE3o</span></label></div>
        </div>
        <div id="grp-origem-suspeita" class="space-y-2">
          <div class="label"><span class="label-text">Qual a origem suspeita da falha? <span class="text-error">*</span></span></div>
          <div class="form-control"><label class="label cursor-pointer justify-start gap-3"><input type="radio" name="origem-suspeita" value="fornecedor" class="radio radio-sm"> <span class="label-text">Falha do processo do Fornecedor</span></label></div>
          <div class="form-control"><label class="label cursor-pointer justify-start gap-3"><input type="radio" name="origem-suspeita" value="embalagem" class="radio radio-sm"> <span class="label-text">Falha proveniente da Embalagem</span></label></div>
        </div>
      </div>
      <div class="grid grid-cols-1 gap-4">
        <label class="form-control w-full"><div class="label"><span class="label-text">Complemento resumido do defeito. <span class="text-error">*</span></span></div><textarea id="frm-complemento-defeito" class="textarea textarea-bordered w-full" rows="3" placeholder="Ex.: Mancha com aspecto de cola, Presilha perfeita n\xE3o trava corretamente, Ru\xEDdo s\xF3 aud\xEDvel ao funcionar..."></textarea></label>
      </div>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <label class="form-control w-full"><div class="label"><span class="label-text">Diferen\xE7a da pe\xE7a NG para a OK <span class="text-error">*</span></span></div><input id="frm-diferenca-okng" type="text" class="input input-bordered w-full" placeholder="Descreva a diferen\xE7a entre a pe\xE7a NG e a OK"></label>
        <label class="form-control w-full"><div class="label"><span class="label-text">Impacto no Ve\xEDculo/Cliente <span class="text-error">*</span></span></div><input id="frm-impacto" type="text" class="input input-bordered w-full" placeholder="Ex.: Impacto est\xE9tico, funcional, seguran\xE7a, satisfa\xE7\xE3o do cliente, etc"></label>
      </div>
      <!-- ABA + Conten\xE7\xE3o + Reparo -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4 items-start">
        <div id="grp-teste-aba" class="space-y-2">
          <div class="label"><span class="label-text">Realizado Teste ABA? <span class="text-error">*</span></span></div>
          <div class="form-control"><label class="label cursor-pointer justify-start gap-3"><input type="radio" name="teste-aba" value="SIM" class="radio radio-sm"> <span class="label-text">Sim</span></label></div>
          <div class="form-control"><label class="label cursor-pointer justify-start gap-3"><input type="radio" name="teste-aba" value="NAO" class="radio radio-sm"> <span class="label-text">N\xE3o</span></label></div>
        </div>
        <label class="form-control w-full" id="grp-resultado-aba">
          <div class="label"><span class="label-text">Resultado do Teste ABA</span></div>
          <input id="frm-resultado-aba" type="text" class="input input-bordered w-full" placeholder="Descreva o resultado do teste">
        </label>
      </div>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div id="grp-contencao" class="space-y-2">
          <div class="label"><span class="label-text">Houve a\xE7\xF5es de Conten\xE7\xE3o? <span class="text-error">*</span></span></div>
          <div class="form-control"><label class="label cursor-pointer justify-start gap-3"><input type="radio" name="contencao" value="Sim, a\xE7\xF5es tomadas, pe\xE7as adicionais inspecionadas e/ou contidas" class="radio radio-sm"> <span class="label-text">Sim, a\xE7\xF5es tomadas, pe\xE7as adicionais inspecionadas e/ou contidas</span></label></div>
          <div class="form-control"><label class="label cursor-pointer justify-start gap-3"><input type="radio" name="contencao" value="N\xE3o, falha conhecida e de baixo impacto, sem a\xE7\xE3o adicional." class="radio radio-sm"> <span class="label-text">N\xE3o, falha conhecida e de baixo impacto, sem a\xE7\xE3o adicional.</span></label></div>
          <div class="form-control"><label class="label cursor-pointer justify-start gap-3"><input type="radio" name="contencao" value="N\xE3o, falha pontual, sem a\xE7\xE3o extra." class="radio radio-sm"> <span class="label-text">N\xE3o, falha pontual, sem a\xE7\xE3o extra.</span></label></div>
        </div>
        <div id="grp-reparo" class="space-y-2">
          <div class="label"><span class="label-text">Tentativa de reparo? <span class="text-error">*</span></span></div>
          <div class="form-control"><label class="label cursor-pointer justify-start gap-3"><input type="radio" name="reparo" value="N\xE3o, pe\xE7a sem possibilidade de reparo." class="radio radio-sm"> <span class="label-text">N\xE3o, pe\xE7a sem possibilidade de reparo.</span></label></div>
          <div class="form-control"><label class="label cursor-pointer justify-start gap-3"><input type="radio" name="reparo" value="Sim, por\xE9m sem sucesso." class="radio radio-sm"> <span class="label-text">Sim, por\xE9m sem sucesso.</span></label></div>
        </div>
      </div>
      <div class="pt-2 flex items-center gap-2">
        <button type="button" id="btn-submit-reclamacao" class="btn btn-primary"><span class="material-icons text-base">save</span><span>Salvar registro</span></button>
        <div id="form-feedback" class="text-sm"></div>
      </div>
    </form>
  </section>

  <!-- Tela: Sucesso p\xF3s-envio -->
  <section id="screen-success" class="hidden">
    <div class="flex items-center gap-2 mb-4">
      <h2 class="text-lg font-semibold">Registro salvo</h2>
    </div>
    <div class="card bg-base-200/50 shadow p-6 max-w-2xl">
      <div class="space-y-2">
        <div class="text-sm opacity-70">Identificador</div>
        <div class="text-2xl font-bold" id="success-id">\u2014</div>
        <div class="text-sm opacity-70 pt-4">BQR</div>
        <div class="text-xl font-semibold" id="success-bqr">\u2014</div>
      </div>
      <div class="mt-6 flex flex-wrap gap-2">
        <button type="button" id="btn-upload-evidencias" class="btn btn-outline">
          <span class="material-icons text-base">upload</span>
          <span>Subir evid\xEAncias</span>
        </button>
        <button type="button" id="btn-success-done" class="btn btn-primary">
          <span class="material-icons text-base">check_circle</span>
          <span>Conclu\xEDdo</span>
        </button>
      </div>
    </div>
  </section>`);let ke=["screen-registro","screen-repo-brands","screen-modelos","screen-versoes","screen-pecas","screen-form","screen-success","screen-pendencias","screen-cancelar"],L=[],M=null;function Q(e){ke.forEach(a=>{let o=document.getElementById(a);o&&o.classList.add("hidden")});let t=document.getElementById(e);t&&t.classList.remove("hidden"),M=e}function w(e){L.push(e),Q(e)}function Oe(){M==="screen-pecas"&&(n.token=(n.token||0)+1),L.pop();let e=L[L.length-1]||"screen-registro";Q(e)}document.addEventListener("click",function(e){e.target.closest(".js-back")&&(e.preventDefault(),Oe())});let B=null,ee=document.querySelector(".js-go-reposicao");ee&&ee.addEventListener("click",()=>{B="Reposi\xE7\xE3o",w("screen-repo-brands")});let te=document.querySelector(".js-go-melhoria");te&&te.addEventListener("click",()=>{B="Melhoria",w("screen-repo-brands")});let ae=document.querySelector(".js-go-subparte");ae&&ae.addEventListener("click",()=>{B="Sub-Parte",w("screen-repo-brands")});let Be=document.getElementById("lbl-marca"),se=document.getElementById("logo-marca"),W=document.getElementById("lista-modelos"),Te=document.getElementById("lbl-modelo"),Y=document.getElementById("lista-versoes"),J=document.getElementById("hero-versoes"),oe={chery:{logo:"https://www.carz.com.my/_next/image?url=https%3A%2F%2Fstatic-content-live.caricarz.com%2Fmedia_library%2Fcarbrand%2F7%2F95673%2Fconversions%2Fchery-thumb.png&w=3840&q=75",hero:"https://amazonasatual.com.br/wp-content/uploads/2022/05/Caoa-Chery-linha-de-producao-na-fabrica.jpg",modelImages:{tiggo5:"https://production.autoforce.com/uploads/version/profile_image/10108/model_main_webp_comprar-1-5-tci_912379ae08.png.webp",tiggo7:"https://storage.googleapis.com/dealersites-content/dealersites/vehicles/models/caoa-chery/original_model_832.webp",tiggo8:"https://production.autoforce.com/uploads/version/profile_image/8006/comprar-plug-in-hybrid_aba6128f4e.png"}},hyundai:{logo:"https://arautosveiculos.com.br/wp-content/uploads/2023/12/hyundai.png",hero:"https://amazonasatual.com.br/wp-content/uploads/2022/05/Caoa-Chery-linha-de-producao-na-fabrica.jpg",modelImages:{hr:"https://www.webmotors.com.br/imagens/prod/379404/HYUNDAI_HR_2.5_TURBO_DIESEL_CS_4WD_MANUAL_37940416571339152.webp",tucson:"https://revistacarro.com.br/wp-content/uploads/2018/05/hyundai_newtucson_gls_1.6_.png"}},changan:{logo:"https://guangcaiauto.com/wp-content/uploads/elementor/thumbs/Changan-logo-qhp368it1awabdxvs5dqs23ptclysu6amga68q1u58.png",hero:"https://amazonasatual.com.br/wp-content/uploads/2022/05/Caoa-Chery-linha-de-producao-na-fabrica.jpg",modelImages:{avatr:"https://sc04.alicdn.com/kf/Hf49af67fd5cf4a3fbb94348c65bae0a5a.png",cs75:"https://image-server.autospot.ru/images/1/0/2/2/1/7/17388157/origin/17388157.png",unit:"https://inchcapelatam.sirv.com/Changan/UNITSC7151AAB6L2/Img_changan%20web_unit_arena_1000x493.png"}}},T=null,De={chery:[{key:"tiggo5",name:"Tiggo 5",tokens:["tiggo","5"]},{key:"tiggo7",name:"Tiggo 7",tokens:["tiggo","7"]},{key:"tiggo8",name:"Tiggo 8",tokens:["tiggo","8"]}],hyundai:[{key:"tucson",name:"Tucson",tokens:["tucson"]},{key:"hr",name:"HR",tokens:["hr"]}],changan:[{key:"avatr",name:"Avatr",tokens:["avatr"]},{key:"cs75",name:"CS75",tokens:["cs75"]},{key:"unit",name:"Uni-t",tokens:["uni","t"]}]};function je(e){return e.toLowerCase().replace(/^job_/,"").replace(/[^a-z0-9_\-]+/g,"_").replace(/([a-z]+)(\d+)/g,"$1_$2").replace(/(\d+)([a-z]+)/g,"$1_$2").split(/[_\-]+/).filter(Boolean)}function Me(e){let t={chery:{},hyundai:{},changan:{}},a=o=>/^job_/i.test(o);return e.forEach(o=>{let s=je(o);if(!s.length)return;let l=s[0];if(!(l in t)||s.length<2)return;let i=s.slice(1),d=De[l]||[],c=null;for(let u of d)if(u.tokens.every(y=>i.includes(y))){c=u;break}if(!c)return;let m=i.filter(u=>!c.tokens.includes(u)).join(" ")||"padr\xE3o";t[l][c.key]||(t[l][c.key]={name:c.name,versions:[]});let g={label:m,table:o},I=t[l][c.key].versions,p=I.findIndex(u=>u.label===g.label);if(p===-1)I.push(g);else{let u=I[p];a(g.table)&&!a(u.table)&&(I[p]=g)}}),Object.keys(t).forEach(o=>{Object.keys(t[o]).forEach(s=>{t[o][s].versions.sort((l,i)=>l.label.localeCompare(i.label))})}),t}async function ne(){if(T)return T;try{let e=b.dataset.apiTablesUrl,a=await(await fetch(e,{headers:{Accept:"application/json"}})).json();T=Me(a.tables||[])}catch(e){T={chery:{},hyundai:{},changan:{}}}return T}async function _e(e){let t=await ne(),a=oe[e]||{};Be.textContent=e.charAt(0).toUpperCase()+e.slice(1),se&&(se.src=a.logo||""),W.innerHTML="";let o=Object.keys(t[e]||{}).sort((s,l)=>(t[e][s].name||s).localeCompare(t[e][l].name||l));o.length?o.forEach(s=>{let l=t[e][s]&&t[e][s].name?t[e][s].name:s,i=document.createElement("div");i.className="flex flex-col items-center gap-3";let d=document.createElement("img");d.className="w-72 h-40 object-contain",d.src=a.modelImages&&a.modelImages[s]||"https://images.unsplash.com/photo-1552519507-da3b142c6e3d?q=80&w=800&auto=format&fit=crop",d.alt=l;let c=document.createElement("button");c.type="button",c.className="btn btn-ghost text-base font-semibold shadow",c.textContent=l.toUpperCase(),c.addEventListener("click",()=>{Fe(e,s),w("screen-versoes")}),i.appendChild(d),i.appendChild(c),W.appendChild(i)}):W.innerHTML='<div class="text-sm opacity-80">Sem modelos cadastrados.</div>',w("screen-modelos")}async function Fe(e,t){let a=await ne(),o=a[e]&&a[e][t]&&a[e][t].name?a[e][t].name:t;Te.textContent=`${o} (${e})`,Y.innerHTML="";let s=oe[e]||{};J&&(J.src=s.hero||J.src);let l=a[e]&&a[e][t]&&a[e][t].versions?a[e][t].versions:[];if(!l.length){Y.innerHTML='<div class="text-sm opacity-80">Sem vers\xF5es para este modelo.</div>';return}function i(d){let c=String(d||"").trim();if(!c)return"";c=c.toLowerCase().replace(/([a-z]+)(\d+)/ig,"$1 $2").replace(/(\d+)([a-z]+)/ig,"$1 $2").replace(/\s+/g," ").trim();let E=c.split(" "),m=[],g=p=>/^\d+$/.test(p),I=p=>/^[a-z]+$/.test(p);for(let p=0;p<E.length;p++){let u=E[p],r=E[p+1],y=E[p+2];if(u==="t"&&g(r)){if(I(y)&&y.length===1){m.push(`T${r}${y.toUpperCase()}`),p+=2;continue}m.push(`T${r}`),p+=1;continue}if(u==="fl"&&g(r)){m.push(`FL${r}`),p+=1;continue}if(g(u)&&r==="v"){m.push(`${u}V`),p+=1;continue}m.push(u.toUpperCase())}return m.join(" ")}l.forEach(d=>{let c=document.createElement("button");c.type="button",c.className="btn bg-white text-black border-none shadow text-base",c.textContent=i(d.label),c.addEventListener("click",()=>{qe({brand:e,modelKey:t,modelName:o,versionLabel:i(d.label),table:d.table}),w("screen-pecas")}),Y.appendChild(c)})}let le=document.getElementById("lista-pecas"),_=document.getElementById("busca-pecas"),ce=document.getElementById("lbl-paginacao"),F=document.getElementById("btn-prev-page"),R=document.getElementById("btn-next-page"),re=document.getElementById("badge-context"),n={token:0,table:null,brand:null,modelName:null,versionLabel:null,pnField:null,descField:null,imgField:null,page:0,pageSize:20,total:0},k=null;function X(e,t){let a=e.map(o=>String(o||"").toLowerCase());for(let o of t){let s=a.indexOf(o);if(s>=0)return e[s]}return null}async function Re(e){let t=b.dataset.apiTablesUrl.replace("/tables",`/tabela/${encodeURIComponent(e)}/columns`);return(await(await fetch(t)).json()).columns||[]}async function Pe(e,t,a,o){let s=b.dataset.apiTablesUrl.replace("/tables",`/tabela/${encodeURIComponent(e)}/rows`),l=new URL(s,window.location.origin);return t&&l.searchParams.set("q",t),a!=null&&l.searchParams.set("limit",String(a)),o!=null&&l.searchParams.set("offset",String(o)),await(await fetch(l.toString())).json()}function $e(e=new Date){let t=String(e.getDate()).padStart(2,"0"),a=String(e.getMonth()+1).padStart(2,"0"),o=String(e.getFullYear());return`${t}/${a}/${o}`}function He(e){try{let t=b.dataset.username||"",a=(o,s)=>{let l=document.getElementById(o);l&&(l.value=s!=null?s:"")};a("frm-data",$e()),a("frm-colaborador",t),a("frm-fornecedor",(e.brand||"").toUpperCase()),a("frm-modelo",e.versionLabel||""),a("frm-pn",e.pn||""),a("frm-partname",e.desc||""),a("frm-quantidade",""),a("frm-lote",""),a("frm-case","")}catch(t){}}function Ue(e){var i,d,c;let t=n.pnField&&(i=e[n.pnField])!=null?i:"",a=n.descField&&(d=e[n.descField])!=null?d:"",o=n.imgField&&(c=e[n.imgField])!=null?c:"",s=document.createElement("div");s.className="bg-base-200/40 rounded-xl p-3 shadow-sm",s.innerHTML=`
      <div class="flex items-center gap-4">
        <div class="w-20 h-20 rounded bg-base-300 overflow-hidden flex items-center justify-center">
          ${o?`<img src="${o}" alt="${t}" class="object-cover w-full h-full"/>`:'<span class="material-icons opacity-60">image</span>'}
        </div>
        <div class="flex-1">
          <div class="text-xl font-semibold tracking-tight">${t||"(sem PN)"}</div>
          <div class="opacity-80">${a||""}</div>
        </div>
        <div class="flex flex-col items-end gap-1">
          <span class="badge badge-warning">${(n.brand||"").toUpperCase()}</span>
          <span class="text-sm opacity-80">${n.versionLabel||""}</span>
        </div>
        <div class="ml-2">
          <button type="button" class="btn btn-ghost btn-circle select-peca" aria-label="Selecionar pe\xE7a">
            <i class="bi bi-chevron-right text-xl"></i>
          </button>
        </div>
      </div>
    `;let l=s.querySelector(".select-peca");return l&&l.addEventListener("click",E=>{if(E.stopPropagation(),B==="Sub-Parte"){let m=document.createElement("div");m.className="toast toast-end toast-top z-[60]",m.style.top="calc(var(--nav-height) + 8px)",m.style.right="12px",m.innerHTML='<div class="alert alert-info shadow">Fluxo de Sub\u2011Parte: telas ap\xF3s a sele\xE7\xE3o da pe\xE7a em constru\xE7\xE3o.</div>',document.body.appendChild(m),setTimeout(()=>m.remove(),3e3);return}k={brand:n.brand,modelName:n.modelName,versionLabel:n.versionLabel,pn:String(t||"").toUpperCase(),desc:String(a||"")},He(k),w("screen-form")}),s}async function P(){if(!n.table)return;let e=n.token,t=_&&_.value||"",a=n.page*n.pageSize,o=await Pe(n.table,t,n.pageSize,a);if(e!==n.token||M!=="screen-pecas")return;let s=o.items||[];n.total=o.total||0,le.innerHTML="",s.forEach(d=>le.appendChild(Ue(d)));let l=Math.min(n.total,a+1),i=Math.min(n.total,a+s.length);ce&&(ce.textContent=`${l||0}\u2013${i||0} de ${n.total}`),F&&(F.disabled=n.page<=0),R&&(R.disabled=a+s.length>=n.total)}async function qe(e){n={...n,token:(n.token||0)+1,table:e.table,brand:e.brand,modelName:e.modelName,versionLabel:e.versionLabel,page:0},re&&(re.textContent=`${e.brand.toUpperCase()} \u2022 ${e.modelName} \u2022 ${e.versionLabel}`);let t=await Re(e.table);n.pnField=X(t,["part_number","pn","partnumber","codigo","cod","seq","reference"]),n.descField=X(t,["part_name","descricao","description","name","desc"]),n.imgField=X(t,["imagem_url","imagem","image","img","foto","picture","pic","photo"]),await P()}F&&F.addEventListener("click",()=>{n.page>0&&(n.page--,P())}),R&&R.addEventListener("click",()=>{n.page++,P()}),_&&_.addEventListener("input",()=>{n.page=0,P()}),document.querySelectorAll(".js-marca").forEach(e=>e.addEventListener("click",()=>_e(e.dataset.marca)));let ie=document.getElementById("btn-pn-nao-cadastrado");ie&&ie.addEventListener("click",()=>{let e=document.createElement("div");e.className="toast toast-end toast-top z-[60]",e.style.top="calc(var(--nav-height) + 8px)",e.style.right="12px",e.innerHTML='<div class="alert alert-info shadow">Em breve: fluxo de PN N\xE3o Cadastrado.</div>',document.body.appendChild(e),setTimeout(()=>e.remove(),3e3)}),L.length=0,w("screen-registro");let D=document.getElementById("btn-submit-reclamacao"),h=document.getElementById("form-feedback"),de=document.getElementById("frm-data"),pe=document.getElementById("frm-colaborador"),me=document.getElementById("frm-fornecedor"),ue=document.getElementById("frm-modelo"),$=document.getElementById("frm-pn"),be=document.getElementById("frm-partname"),H=document.getElementById("frm-quantidade"),fe=document.getElementById("frm-lote"),ge=document.getElementById("frm-case"),U=document.getElementById("frm-onde-encontrou"),N=document.getElementById("frm-grupo-falha"),A=document.getElementById("frm-modo-falha"),ve=document.getElementById("grp-onde-problema"),he=document.getElementById("grp-origem-suspeita"),q=document.getElementById("frm-complemento-defeito"),z=document.getElementById("frm-diferenca-okng"),V=document.getElementById("frm-impacto"),ye=document.getElementById("grp-teste-aba"),Z=document.getElementById("grp-resultado-aba"),C=document.getElementById("frm-resultado-aba"),xe=document.getElementById("grp-contencao"),Ee=document.getElementById("grp-reparo"),we=document.getElementById("success-id"),Ie=document.getElementById("success-bqr"),Ae=document.getElementById("btn-success-done"),Ce=document.getElementById("btn-upload-evidencias");function j(e,t){let a=document.createElement("div");a.className="toast toast-end toast-top z-[60]",a.style.top="calc(var(--nav-height) + 8px)",a.style.right="12px";let o=e==="error"?"alert-error":e==="warning"?"alert-warning":"alert-success";a.innerHTML=`<div class="alert ${o} shadow">${t}</div>`,document.body.appendChild(a),setTimeout(()=>a.remove(),3e3)}function f(e,t){e&&(t?e.classList.add("input-error"):e.classList.remove("input-error"))}function O(e,t){e&&(t?e.classList.add("select-error"):e.classList.remove("select-error"))}function x(e,t){e&&e.classList.toggle("text-error",!!t)}function G(e){let t=document.querySelector(`input[name="${e}"]:checked`);return t&&t.value||""}function ze(){G("teste-aba")==="SIM"?Qe(Z):(Ne(Z),C&&(C.value="",C.classList.remove("input-error")))}document.querySelectorAll('input[name="teste-aba"]').forEach(e=>e.addEventListener("change",ze)),Ne(Z);let Ve={APAR\u00CANCIA:["AMASSADO","CONTAMINA\xC7\xC3O","DANIFICADO","DEFORMADO","MANCHADO","RISCADO","MOLHADO","DEFEITO DE PINTURA"],FUNCIONAL:["MAL FUNCIONAMENTO","OXIDADO","RU\xCDDO","TRINCADO","FALHA DE VEDA\xC7\xC3O","OBJETO SOLTO","N\xC3O ATUA","QUEBRADO","ROMPIDO"],MONTABILIDADE:["N\xC3O \xC9 POSSIVEL MONTAR","DESALINHADO","SOLTO","BAIXA RETEN\xC7\xC3O","MODELO DIFERENTE","FALTANDO","GAP","FLUSH","INTERFER\xCANCIA","ENCAIXE INCORRETO","FORA DE SPEC","QUANTIDADE ERRADA"]};function Ge(e){if(!A)return;let t=A;t.innerHTML="";let a=document.createElement("option");a.value="",a.selected=!0,a.textContent="Selecione o modo",t.appendChild(a),(Ve[e]||[]).forEach(s=>{let l=document.createElement("option");l.value=s,l.textContent=s,t.appendChild(l)})}N&&N.addEventListener("change",function(){Ge(N.value),A&&(A.value="")});async function Se(){if(D){D.disabled=!0,h&&(h.textContent="",h.className="text-sm");try{let e=b.dataset.submitUrl;if(!e){j("error","Endpoint de envio n\xE3o configurado.");return}let t=parseInt(H&&H.value,10),a=$&&($.value||"").trim(),o=U&&U.value,s=N&&N.value,l=A&&A.value,i=(()=>{let S=document.querySelector('input[name="onde-problema"]:checked');return S?S.value:""})(),d=(()=>{let S=document.querySelector('input[name="origem-suspeita"]:checked');return S?S.value:""})(),c=q&&(q.value||"").trim(),E=z&&(z.value||"").trim(),m=V&&(V.value||"").trim(),g=G("teste-aba"),I=C&&(C.value||"").trim(),p=G("contencao"),u=G("reparo"),r=!1;if(!t||t<=0?(f(H,!0),r=!0):f(H,!1),a?f($,!1):(f($,!0),r=!0),o?O(U,!1):(O(U,!0),r=!0),s?O(N,!1):(O(N,!0),r=!0),l?O(A,!1):(O(A,!0),r=!0),i?x(ve,!1):(x(ve,!0),r=!0),d?x(he,!1):(x(he,!0),r=!0),c?f(q,!1):(f(q,!0),r=!0),E?f(z,!1):(f(z,!0),r=!0),m?f(V,!1):(f(V,!0),r=!0),g?x(ye,!1):(x(ye,!0),r=!0),g==="SIM"?I?f(C,!1):(f(C,!0),r=!0):f(C,!1),p?x(xe,!1):(x(xe,!0),r=!0),u?x(Ee,!1):(x(Ee,!0),r=!0),r){h&&(h.textContent="Corrija os campos destacados.",h.classList.add("text-error"));return}let y={tipo_id:B==="Melhoria"?"Melhoria":"Reposi\xE7\xE3o",data:de&&de.value,colaborador:pe&&pe.value,marca:k&&k.brand?String(k.brand).toUpperCase():me&&me.value,modelo:ue&&ue.value,part_number:a,part_name:be&&be.value,qtde:t,lote:fe&&fe.value,lote_case:ge&&ge.value,local_problema:o,grupo_falha:s,modo_falha:l,origem:d,descricao_problema:c,diferenca_okng:E,impacto:m};y.teste_aba=g,y.resultado_aba=g==="SIM"?I:"",y.contencao=p,y.reparo=u;let K=await fetch(e,{method:"POST",headers:{"Content-Type":"application/json",Accept:"application/json"},body:JSON.stringify(y)}),v=await K.json().catch(()=>({ok:!1,error:"Erro de parse"}));if(!K.ok||!v.ok){let S=v&&v.error?v.error:`Falha ao salvar (HTTP ${K.status})`;h&&(h.textContent=S,h.classList.add("text-error")),j("error",S);return}j("success","Registro salvo com sucesso."),we&&(we.textContent=v&&v.id?String(v.id):"\u2014"),Ie&&(Ie.textContent=v&&v.bqr?String(v.bqr):`BQRC ${v&&v.id?v.id:"\u2014"}`),w("screen-success")}catch(e){let t="Erro inesperado ao salvar.";h&&(h.textContent=t,h.classList.add("text-error")),j("error",t)}finally{D.disabled=!1}}}D&&D.addEventListener("click",Se);let Le=document.getElementById("form-reclamacao");Le&&Le.addEventListener("submit",function(e){e.preventDefault(),Se()}),Ce&&Ce.addEventListener("click",function(){j("info","Em breve: upload de evid\xEAncias.")}),Ae&&Ae.addEventListener("click",function(){L.length=0,k=null,M==="screen-pecas"&&(n.token=(n.token||0)+1),Q("screen-registro"),L.push("screen-registro")})})();})();
