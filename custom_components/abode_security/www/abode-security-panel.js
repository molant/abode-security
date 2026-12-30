function t(t,e,o,r){var i,a=arguments.length,s=a<3?e:null===r?r=Object.getOwnPropertyDescriptor(e,o):r;if("object"==typeof Reflect&&"function"==typeof Reflect.decorate)s=Reflect.decorate(t,e,o,r);else for(var n=t.length-1;n>=0;n--)(i=t[n])&&(s=(a<3?i(s):a>3?i(e,o,s):i(e,o))||s);return a>3&&s&&Object.defineProperty(e,o,s),s}"function"==typeof SuppressedError&&SuppressedError;const e=globalThis,o=e.ShadowRoot&&(void 0===e.ShadyCSS||e.ShadyCSS.nativeShadow)&&"adoptedStyleSheets"in Document.prototype&&"replace"in CSSStyleSheet.prototype,r=Symbol(),i=new WeakMap;let a=class{constructor(t,e,o){if(this._$cssResult$=!0,o!==r)throw Error("CSSResult is not constructable. Use `unsafeCSS` or `css` instead.");this.cssText=t,this.t=e}get styleSheet(){let t=this.o;const e=this.t;if(o&&void 0===t){const o=void 0!==e&&1===e.length;o&&(t=i.get(e)),void 0===t&&((this.o=t=new CSSStyleSheet).replaceSync(this.cssText),o&&i.set(e,t))}return t}toString(){return this.cssText}};const s=(t,...e)=>{const o=1===t.length?t[0]:e.reduce((e,o,r)=>e+(t=>{if(!0===t._$cssResult$)return t.cssText;if("number"==typeof t)return t;throw Error("Value passed to 'css' function must be a 'css' function result: "+t+". Use 'unsafeCSS' to pass non-literal values, but take care to ensure page security.")})(o)+t[r+1],t[0]);return new a(o,t,r)},n=o?t=>t:t=>t instanceof CSSStyleSheet?(t=>{let e="";for(const o of t.cssRules)e+=o.cssText;return(t=>new a("string"==typeof t?t:t+"",void 0,r))(e)})(t):t,{is:l,defineProperty:c,getOwnPropertyDescriptor:d,getOwnPropertyNames:h,getOwnPropertySymbols:p,getPrototypeOf:u}=Object,g=globalThis,m=g.trustedTypes,b=m?m.emptyScript:"",f=g.reactiveElementPolyfillSupport,_=(t,e)=>t,y={toAttribute(t,e){switch(e){case Boolean:t=t?b:null;break;case Object:case Array:t=null==t?t:JSON.stringify(t)}return t},fromAttribute(t,e){let o=t;switch(e){case Boolean:o=null!==t;break;case Number:o=null===t?null:Number(t);break;case Object:case Array:try{o=JSON.parse(t)}catch(t){o=null}}return o}},v=(t,e)=>!l(t,e),x={attribute:!0,type:String,converter:y,reflect:!1,useDefault:!1,hasChanged:v};Symbol.metadata??=Symbol("metadata"),g.litPropertyMetadata??=new WeakMap;let $=class extends HTMLElement{static addInitializer(t){this._$Ei(),(this.l??=[]).push(t)}static get observedAttributes(){return this.finalize(),this._$Eh&&[...this._$Eh.keys()]}static createProperty(t,e=x){if(e.state&&(e.attribute=!1),this._$Ei(),this.prototype.hasOwnProperty(t)&&((e=Object.create(e)).wrapped=!0),this.elementProperties.set(t,e),!e.noAccessor){const o=Symbol(),r=this.getPropertyDescriptor(t,o,e);void 0!==r&&c(this.prototype,t,r)}}static getPropertyDescriptor(t,e,o){const{get:r,set:i}=d(this.prototype,t)??{get(){return this[e]},set(t){this[e]=t}};return{get:r,set(e){const a=r?.call(this);i?.call(this,e),this.requestUpdate(t,a,o)},configurable:!0,enumerable:!0}}static getPropertyOptions(t){return this.elementProperties.get(t)??x}static _$Ei(){if(this.hasOwnProperty(_("elementProperties")))return;const t=u(this);t.finalize(),void 0!==t.l&&(this.l=[...t.l]),this.elementProperties=new Map(t.elementProperties)}static finalize(){if(this.hasOwnProperty(_("finalized")))return;if(this.finalized=!0,this._$Ei(),this.hasOwnProperty(_("properties"))){const t=this.properties,e=[...h(t),...p(t)];for(const o of e)this.createProperty(o,t[o])}const t=this[Symbol.metadata];if(null!==t){const e=litPropertyMetadata.get(t);if(void 0!==e)for(const[t,o]of e)this.elementProperties.set(t,o)}this._$Eh=new Map;for(const[t,e]of this.elementProperties){const o=this._$Eu(t,e);void 0!==o&&this._$Eh.set(o,t)}this.elementStyles=this.finalizeStyles(this.styles)}static finalizeStyles(t){const e=[];if(Array.isArray(t)){const o=new Set(t.flat(1/0).reverse());for(const t of o)e.unshift(n(t))}else void 0!==t&&e.push(n(t));return e}static _$Eu(t,e){const o=e.attribute;return!1===o?void 0:"string"==typeof o?o:"string"==typeof t?t.toLowerCase():void 0}constructor(){super(),this._$Ep=void 0,this.isUpdatePending=!1,this.hasUpdated=!1,this._$Em=null,this._$Ev()}_$Ev(){this._$ES=new Promise(t=>this.enableUpdating=t),this._$AL=new Map,this._$E_(),this.requestUpdate(),this.constructor.l?.forEach(t=>t(this))}addController(t){(this._$EO??=new Set).add(t),void 0!==this.renderRoot&&this.isConnected&&t.hostConnected?.()}removeController(t){this._$EO?.delete(t)}_$E_(){const t=new Map,e=this.constructor.elementProperties;for(const o of e.keys())this.hasOwnProperty(o)&&(t.set(o,this[o]),delete this[o]);t.size>0&&(this._$Ep=t)}createRenderRoot(){const t=this.shadowRoot??this.attachShadow(this.constructor.shadowRootOptions);return((t,r)=>{if(o)t.adoptedStyleSheets=r.map(t=>t instanceof CSSStyleSheet?t:t.styleSheet);else for(const o of r){const r=document.createElement("style"),i=e.litNonce;void 0!==i&&r.setAttribute("nonce",i),r.textContent=o.cssText,t.appendChild(r)}})(t,this.constructor.elementStyles),t}connectedCallback(){this.renderRoot??=this.createRenderRoot(),this.enableUpdating(!0),this._$EO?.forEach(t=>t.hostConnected?.())}enableUpdating(t){}disconnectedCallback(){this._$EO?.forEach(t=>t.hostDisconnected?.())}attributeChangedCallback(t,e,o){this._$AK(t,o)}_$ET(t,e){const o=this.constructor.elementProperties.get(t),r=this.constructor._$Eu(t,o);if(void 0!==r&&!0===o.reflect){const i=(void 0!==o.converter?.toAttribute?o.converter:y).toAttribute(e,o.type);this._$Em=t,null==i?this.removeAttribute(r):this.setAttribute(r,i),this._$Em=null}}_$AK(t,e){const o=this.constructor,r=o._$Eh.get(t);if(void 0!==r&&this._$Em!==r){const t=o.getPropertyOptions(r),i="function"==typeof t.converter?{fromAttribute:t.converter}:void 0!==t.converter?.fromAttribute?t.converter:y;this._$Em=r;const a=i.fromAttribute(e,t.type);this[r]=a??this._$Ej?.get(r)??a,this._$Em=null}}requestUpdate(t,e,o,r=!1,i){if(void 0!==t){const a=this.constructor;if(!1===r&&(i=this[t]),o??=a.getPropertyOptions(t),!((o.hasChanged??v)(i,e)||o.useDefault&&o.reflect&&i===this._$Ej?.get(t)&&!this.hasAttribute(a._$Eu(t,o))))return;this.C(t,e,o)}!1===this.isUpdatePending&&(this._$ES=this._$EP())}C(t,e,{useDefault:o,reflect:r,wrapped:i},a){o&&!(this._$Ej??=new Map).has(t)&&(this._$Ej.set(t,a??e??this[t]),!0!==i||void 0!==a)||(this._$AL.has(t)||(this.hasUpdated||o||(e=void 0),this._$AL.set(t,e)),!0===r&&this._$Em!==t&&(this._$Eq??=new Set).add(t))}async _$EP(){this.isUpdatePending=!0;try{await this._$ES}catch(t){Promise.reject(t)}const t=this.scheduleUpdate();return null!=t&&await t,!this.isUpdatePending}scheduleUpdate(){return this.performUpdate()}performUpdate(){if(!this.isUpdatePending)return;if(!this.hasUpdated){if(this.renderRoot??=this.createRenderRoot(),this._$Ep){for(const[t,e]of this._$Ep)this[t]=e;this._$Ep=void 0}const t=this.constructor.elementProperties;if(t.size>0)for(const[e,o]of t){const{wrapped:t}=o,r=this[e];!0!==t||this._$AL.has(e)||void 0===r||this.C(e,void 0,o,r)}}let t=!1;const e=this._$AL;try{t=this.shouldUpdate(e),t?(this.willUpdate(e),this._$EO?.forEach(t=>t.hostUpdate?.()),this.update(e)):this._$EM()}catch(e){throw t=!1,this._$EM(),e}t&&this._$AE(e)}willUpdate(t){}_$AE(t){this._$EO?.forEach(t=>t.hostUpdated?.()),this.hasUpdated||(this.hasUpdated=!0,this.firstUpdated(t)),this.updated(t)}_$EM(){this._$AL=new Map,this.isUpdatePending=!1}get updateComplete(){return this.getUpdateComplete()}getUpdateComplete(){return this._$ES}shouldUpdate(t){return!0}update(t){this._$Eq&&=this._$Eq.forEach(t=>this._$ET(t,this[t])),this._$EM()}updated(t){}firstUpdated(t){}};$.elementStyles=[],$.shadowRootOptions={mode:"open"},$[_("elementProperties")]=new Map,$[_("finalized")]=new Map,f?.({ReactiveElement:$}),(g.reactiveElementVersions??=[]).push("2.1.2");const w=globalThis,k=t=>t,E=w.trustedTypes,A=E?E.createPolicy("lit-html",{createHTML:t=>t}):void 0,S="$lit$",C=`lit$${Math.random().toFixed(9).slice(2)}$`,T="?"+C,z=`<${T}>`,M=document,I=()=>M.createComment(""),D=t=>null===t||"object"!=typeof t&&"function"!=typeof t,P=Array.isArray,N="[ \t\n\f\r]",R=/<(?:(!--|\/[^a-zA-Z])|(\/?[a-zA-Z][^>\s]*)|(\/?$))/g,O=/-->/g,F=/>/g,U=RegExp(`>|${N}(?:([^\\s"'>=/]+)(${N}*=${N}*(?:[^ \t\n\f\r"'\`<>=]|("|')|))|$)`,"g"),H=/'/g,j=/"/g,L=/^(?:script|style|textarea|title)$/i,B=(t=>(e,...o)=>({_$litType$:t,strings:e,values:o}))(1),W=Symbol.for("lit-noChange"),q=Symbol.for("lit-nothing"),V=new WeakMap,K=M.createTreeWalker(M,129);function G(t,e){if(!P(t)||!t.hasOwnProperty("raw"))throw Error("invalid template strings array");return void 0!==A?A.createHTML(e):e}class J{constructor({strings:t,_$litType$:e},o){let r;this.parts=[];let i=0,a=0;const s=t.length-1,n=this.parts,[l,c]=((t,e)=>{const o=t.length-1,r=[];let i,a=2===e?"<svg>":3===e?"<math>":"",s=R;for(let e=0;e<o;e++){const o=t[e];let n,l,c=-1,d=0;for(;d<o.length&&(s.lastIndex=d,l=s.exec(o),null!==l);)d=s.lastIndex,s===R?"!--"===l[1]?s=O:void 0!==l[1]?s=F:void 0!==l[2]?(L.test(l[2])&&(i=RegExp("</"+l[2],"g")),s=U):void 0!==l[3]&&(s=U):s===U?">"===l[0]?(s=i??R,c=-1):void 0===l[1]?c=-2:(c=s.lastIndex-l[2].length,n=l[1],s=void 0===l[3]?U:'"'===l[3]?j:H):s===j||s===H?s=U:s===O||s===F?s=R:(s=U,i=void 0);const h=s===U&&t[e+1].startsWith("/>")?" ":"";a+=s===R?o+z:c>=0?(r.push(n),o.slice(0,c)+S+o.slice(c)+C+h):o+C+(-2===c?e:h)}return[G(t,a+(t[o]||"<?>")+(2===e?"</svg>":3===e?"</math>":"")),r]})(t,e);if(this.el=J.createElement(l,o),K.currentNode=this.el.content,2===e||3===e){const t=this.el.content.firstChild;t.replaceWith(...t.childNodes)}for(;null!==(r=K.nextNode())&&n.length<s;){if(1===r.nodeType){if(r.hasAttributes())for(const t of r.getAttributeNames())if(t.endsWith(S)){const e=c[a++],o=r.getAttribute(t).split(C),s=/([.?@])?(.*)/.exec(e);n.push({type:1,index:i,name:s[2],strings:o,ctor:"."===s[1]?tt:"?"===s[1]?et:"@"===s[1]?ot:Y}),r.removeAttribute(t)}else t.startsWith(C)&&(n.push({type:6,index:i}),r.removeAttribute(t));if(L.test(r.tagName)){const t=r.textContent.split(C),e=t.length-1;if(e>0){r.textContent=E?E.emptyScript:"";for(let o=0;o<e;o++)r.append(t[o],I()),K.nextNode(),n.push({type:2,index:++i});r.append(t[e],I())}}}else if(8===r.nodeType)if(r.data===T)n.push({type:2,index:i});else{let t=-1;for(;-1!==(t=r.data.indexOf(C,t+1));)n.push({type:7,index:i}),t+=C.length-1}i++}}static createElement(t,e){const o=M.createElement("template");return o.innerHTML=t,o}}function X(t,e,o=t,r){if(e===W)return e;let i=void 0!==r?o._$Co?.[r]:o._$Cl;const a=D(e)?void 0:e._$litDirective$;return i?.constructor!==a&&(i?._$AO?.(!1),void 0===a?i=void 0:(i=new a(t),i._$AT(t,o,r)),void 0!==r?(o._$Co??=[])[r]=i:o._$Cl=i),void 0!==i&&(e=X(t,i._$AS(t,e.values),i,r)),e}class Z{constructor(t,e){this._$AV=[],this._$AN=void 0,this._$AD=t,this._$AM=e}get parentNode(){return this._$AM.parentNode}get _$AU(){return this._$AM._$AU}u(t){const{el:{content:e},parts:o}=this._$AD,r=(t?.creationScope??M).importNode(e,!0);K.currentNode=r;let i=K.nextNode(),a=0,s=0,n=o[0];for(;void 0!==n;){if(a===n.index){let e;2===n.type?e=new Q(i,i.nextSibling,this,t):1===n.type?e=new n.ctor(i,n.name,n.strings,this,t):6===n.type&&(e=new rt(i,this,t)),this._$AV.push(e),n=o[++s]}a!==n?.index&&(i=K.nextNode(),a++)}return K.currentNode=M,r}p(t){let e=0;for(const o of this._$AV)void 0!==o&&(void 0!==o.strings?(o._$AI(t,o,e),e+=o.strings.length-2):o._$AI(t[e])),e++}}class Q{get _$AU(){return this._$AM?._$AU??this._$Cv}constructor(t,e,o,r){this.type=2,this._$AH=q,this._$AN=void 0,this._$AA=t,this._$AB=e,this._$AM=o,this.options=r,this._$Cv=r?.isConnected??!0}get parentNode(){let t=this._$AA.parentNode;const e=this._$AM;return void 0!==e&&11===t?.nodeType&&(t=e.parentNode),t}get startNode(){return this._$AA}get endNode(){return this._$AB}_$AI(t,e=this){t=X(this,t,e),D(t)?t===q||null==t||""===t?(this._$AH!==q&&this._$AR(),this._$AH=q):t!==this._$AH&&t!==W&&this._(t):void 0!==t._$litType$?this.$(t):void 0!==t.nodeType?this.T(t):(t=>P(t)||"function"==typeof t?.[Symbol.iterator])(t)?this.k(t):this._(t)}O(t){return this._$AA.parentNode.insertBefore(t,this._$AB)}T(t){this._$AH!==t&&(this._$AR(),this._$AH=this.O(t))}_(t){this._$AH!==q&&D(this._$AH)?this._$AA.nextSibling.data=t:this.T(M.createTextNode(t)),this._$AH=t}$(t){const{values:e,_$litType$:o}=t,r="number"==typeof o?this._$AC(t):(void 0===o.el&&(o.el=J.createElement(G(o.h,o.h[0]),this.options)),o);if(this._$AH?._$AD===r)this._$AH.p(e);else{const t=new Z(r,this),o=t.u(this.options);t.p(e),this.T(o),this._$AH=t}}_$AC(t){let e=V.get(t.strings);return void 0===e&&V.set(t.strings,e=new J(t)),e}k(t){P(this._$AH)||(this._$AH=[],this._$AR());const e=this._$AH;let o,r=0;for(const i of t)r===e.length?e.push(o=new Q(this.O(I()),this.O(I()),this,this.options)):o=e[r],o._$AI(i),r++;r<e.length&&(this._$AR(o&&o._$AB.nextSibling,r),e.length=r)}_$AR(t=this._$AA.nextSibling,e){for(this._$AP?.(!1,!0,e);t!==this._$AB;){const e=k(t).nextSibling;k(t).remove(),t=e}}setConnected(t){void 0===this._$AM&&(this._$Cv=t,this._$AP?.(t))}}class Y{get tagName(){return this.element.tagName}get _$AU(){return this._$AM._$AU}constructor(t,e,o,r,i){this.type=1,this._$AH=q,this._$AN=void 0,this.element=t,this.name=e,this._$AM=r,this.options=i,o.length>2||""!==o[0]||""!==o[1]?(this._$AH=Array(o.length-1).fill(new String),this.strings=o):this._$AH=q}_$AI(t,e=this,o,r){const i=this.strings;let a=!1;if(void 0===i)t=X(this,t,e,0),a=!D(t)||t!==this._$AH&&t!==W,a&&(this._$AH=t);else{const r=t;let s,n;for(t=i[0],s=0;s<i.length-1;s++)n=X(this,r[o+s],e,s),n===W&&(n=this._$AH[s]),a||=!D(n)||n!==this._$AH[s],n===q?t=q:t!==q&&(t+=(n??"")+i[s+1]),this._$AH[s]=n}a&&!r&&this.j(t)}j(t){t===q?this.element.removeAttribute(this.name):this.element.setAttribute(this.name,t??"")}}class tt extends Y{constructor(){super(...arguments),this.type=3}j(t){this.element[this.name]=t===q?void 0:t}}class et extends Y{constructor(){super(...arguments),this.type=4}j(t){this.element.toggleAttribute(this.name,!!t&&t!==q)}}class ot extends Y{constructor(t,e,o,r,i){super(t,e,o,r,i),this.type=5}_$AI(t,e=this){if((t=X(this,t,e,0)??q)===W)return;const o=this._$AH,r=t===q&&o!==q||t.capture!==o.capture||t.once!==o.once||t.passive!==o.passive,i=t!==q&&(o===q||r);r&&this.element.removeEventListener(this.name,this,o),i&&this.element.addEventListener(this.name,this,t),this._$AH=t}handleEvent(t){"function"==typeof this._$AH?this._$AH.call(this.options?.host??this.element,t):this._$AH.handleEvent(t)}}class rt{constructor(t,e,o){this.element=t,this.type=6,this._$AN=void 0,this._$AM=e,this.options=o}get _$AU(){return this._$AM._$AU}_$AI(t){X(this,t)}}const it={I:Q},at=w.litHtmlPolyfillSupport;at?.(J,Q),(w.litHtmlVersions??=[]).push("3.3.2");const st=globalThis;let nt=class extends ${constructor(){super(...arguments),this.renderOptions={host:this},this._$Do=void 0}createRenderRoot(){const t=super.createRenderRoot();return this.renderOptions.renderBefore??=t.firstChild,t}update(t){const e=this.render();this.hasUpdated||(this.renderOptions.isConnected=this.isConnected),super.update(t),this._$Do=((t,e,o)=>{const r=o?.renderBefore??e;let i=r._$litPart$;if(void 0===i){const t=o?.renderBefore??null;r._$litPart$=i=new Q(e.insertBefore(I(),t),t,void 0,o??{})}return i._$AI(t),i})(e,this.renderRoot,this.renderOptions)}connectedCallback(){super.connectedCallback(),this._$Do?.setConnected(!0)}disconnectedCallback(){super.disconnectedCallback(),this._$Do?.setConnected(!1)}render(){return W}};nt._$litElement$=!0,nt.finalized=!0,st.litElementHydrateSupport?.({LitElement:nt});const lt=st.litElementPolyfillSupport;lt?.({LitElement:nt}),(st.litElementVersions??=[]).push("4.2.2");const ct=t=>(e,o)=>{void 0!==o?o.addInitializer(()=>{customElements.define(t,e)}):customElements.define(t,e)},dt={attribute:!0,type:String,converter:y,reflect:!1,hasChanged:v},ht=(t=dt,e,o)=>{const{kind:r,metadata:i}=o;let a=globalThis.litPropertyMetadata.get(i);if(void 0===a&&globalThis.litPropertyMetadata.set(i,a=new Map),"setter"===r&&((t=Object.create(t)).wrapped=!0),a.set(o.name,t),"accessor"===r){const{name:r}=o;return{set(o){const i=e.get.call(this);e.set.call(this,o),this.requestUpdate(r,i,t,!0,o)},init(e){return void 0!==e&&this.C(r,void 0,t,e),e}}}if("setter"===r){const{name:r}=o;return function(o){const i=this[r];e.call(this,o),this.requestUpdate(r,i,t,!0,o)}}throw Error("Unsupported decorator location: "+r)};function pt(t){return(e,o)=>"object"==typeof o?ht(t,e,o):((t,e,o)=>{const r=e.hasOwnProperty(o);return e.constructor.createProperty(o,t),r?Object.getOwnPropertyDescriptor(e,o):void 0})(t,e,o)}function ut(t){return pt({...t,state:!0,attribute:!1})}function gt(t,e){if(t instanceof Error)return t.message||e;if("object"==typeof t&&null!==t&&"message"in t){const{message:e}=t;if("string"==typeof e&&e)return e}return e}async function mt(t){return(await t.callWS({type:"abode_security/actions/list"})).actions}async function bt(t,e,o){return t.callWS({type:"abode_security/actions/update",action_id:e,...o})}async function ft(t){return t.callWS({type:"abode_security/config/get"})}const _t=1,yt=2,vt=3,xt=4,$t=t=>(...e)=>({_$litDirective$:t,values:e});let wt=class{constructor(t){}get _$AU(){return this._$AM._$AU}_$AT(t,e,o){this._$Ct=t,this._$AM=e,this._$Ci=o}_$AS(t,e){return this.update(t,e)}update(t,e){return this.render(...e)}};const{I:kt}=it,Et=t=>t,At=()=>document.createComment(""),St=(t,e,o)=>{const r=t._$AA.parentNode,i=void 0===e?t._$AB:e._$AA;if(void 0===o){const e=r.insertBefore(At(),i),a=r.insertBefore(At(),i);o=new kt(e,a,t,t.options)}else{const e=o._$AB.nextSibling,a=o._$AM,s=a!==t;if(s){let e;o._$AQ?.(t),o._$AM=t,void 0!==o._$AP&&(e=t._$AU)!==a._$AU&&o._$AP(e)}if(e!==i||s){let t=o._$AA;for(;t!==e;){const e=Et(t).nextSibling;Et(r).insertBefore(t,i),t=e}}}return o},Ct=(t,e,o=t)=>(t._$AI(e,o),t),Tt={},zt=(t,e=Tt)=>t._$AH=e,Mt=t=>{t._$AR(),t._$AA.remove()},It=(t,e,o)=>{const r=new Map;for(let i=e;i<=o;i++)r.set(t[i],i);return r},Dt=$t(class extends wt{constructor(t){if(super(t),t.type!==yt)throw Error("repeat() can only be used in text expressions")}dt(t,e,o){let r;void 0===o?o=e:void 0!==e&&(r=e);const i=[],a=[];let s=0;for(const e of t)i[s]=r?r(e,s):s,a[s]=o(e,s),s++;return{values:a,keys:i}}render(t,e,o){return this.dt(t,e,o).values}update(t,[e,o,r]){const i=(t=>t._$AH)(t),{values:a,keys:s}=this.dt(e,o,r);if(!Array.isArray(i))return this.ut=s,a;const n=this.ut??=[],l=[];let c,d,h=0,p=i.length-1,u=0,g=a.length-1;for(;h<=p&&u<=g;)if(null===i[h])h++;else if(null===i[p])p--;else if(n[h]===s[u])l[u]=Ct(i[h],a[u]),h++,u++;else if(n[p]===s[g])l[g]=Ct(i[p],a[g]),p--,g--;else if(n[h]===s[g])l[g]=Ct(i[h],a[g]),St(t,l[g+1],i[h]),h++,g--;else if(n[p]===s[u])l[u]=Ct(i[p],a[u]),St(t,i[h],i[p]),p--,u++;else if(void 0===c&&(c=It(s,u,g),d=It(n,h,p)),c.has(n[h]))if(c.has(n[p])){const e=d.get(s[u]),o=void 0!==e?i[e]:null;if(null===o){const e=St(t,i[h]);Ct(e,a[u]),l[u]=e}else l[u]=Ct(o,a[u]),St(t,i[h],o),i[e]=null;u++}else Mt(i[p]),p--;else Mt(i[h]),h++;for(;u<=g;){const e=St(t,l[g+1]);Ct(e,a[u]),l[u++]=e}for(;h<=p;){const t=i[h++];null!==t&&Mt(t)}return this.ut=s,zt(t,l),W}});let Pt=0;const Nt=[],Rt=["a[href]","button:not([disabled])",'input:not([disabled]):not([type="hidden"])',"textarea:not([disabled])","select:not([disabled])",'[tabindex]:not([tabindex="-1"])'].join(",");let Ot=class extends nt{constructor(){super(...arguments),this.heading="",this.variant="dialog",this.size="sm",this.dismissOnOverlay=!0,this.dismissOnEscape=!0,this._hasFooterContent=!1,this._headingId="abode-modal-heading-"+ ++Pt,this._previouslyFocused=null,this._onOverlayClick=t=>{this.dismissOnOverlay&&t.target===t.currentTarget&&this._dismiss()},this._onDocKeydown=t=>{this.dismissOnEscape&&Nt[Nt.length-1]===this&&"Escape"===t.key&&this._dismiss()},this._onFooterSlotChange=t=>{const e=t.target;this._hasFooterContent=e.assignedElements().length>0},this._onSentinelStartFocus=()=>{this._redirectFocus("last")},this._onSentinelEndFocus=()=>{this._redirectFocus("first")}}_redirectFocus(t){const e=this._getFocusable();if(0===e.length)return void this._focusBox();("first"===t?e[0]:e[e.length-1]).focus()}_getFocusable(){const t=this.shadowRoot?.querySelectorAll('slot:not([name]), slot[name="footer"]');if(!t)return[];const e=[];for(const o of t)for(const t of o.assignedElements({flatten:!0}))t instanceof HTMLElement&&(t.matches(Rt)&&e.push(t),e.push(...t.querySelectorAll(Rt)));return e.filter(t=>t.tabIndex>=0)}_focusBox(){const t=this.shadowRoot?.querySelector(".modal-box");t?.focus()}_dismiss(){this.dispatchEvent(new CustomEvent("dismiss",{bubbles:!0,composed:!0}))}connectedCallback(){super.connectedCallback(),null===this._previouslyFocused&&(this._previouslyFocused=document.activeElement),Nt.push(this),document.addEventListener("keydown",this._onDocKeydown)}disconnectedCallback(){super.disconnectedCallback(),document.removeEventListener("keydown",this._onDocKeydown);const t=Nt.indexOf(this);-1!==t&&Nt.splice(t,1);const e=document.activeElement;(!e||e===document.body||this.contains(e))&&this._previouslyFocused?.focus?.(),this._previouslyFocused=null}firstUpdated(){const t=this._getFocusable();t.length>0?t[0].focus():this._focusBox()}render(){return B`
      <div class="modal-overlay" @click=${this._onOverlayClick}>
        <span
          class="focus-sentinel focus-sentinel-start"
          tabindex="0"
          @focus=${this._onSentinelStartFocus}
        ></span>
        <div
          class="modal-box"
          role=${this.variant}
          aria-modal="true"
          aria-labelledby=${this._headingId}
          data-size=${this.size}
          tabindex="-1"
        >
          <h2 id=${this._headingId}>${this.heading}</h2>
          <slot></slot>
          <div class="modal-footer" ?hidden=${!this._hasFooterContent}>
            <slot name="footer" @slotchange=${this._onFooterSlotChange}></slot>
          </div>
        </div>
        <span
          class="focus-sentinel focus-sentinel-end"
          tabindex="0"
          @focus=${this._onSentinelEndFocus}
        ></span>
      </div>
    `}};function Ft(t,e,o="unavailable"){return t.states?.[e]?.state??o}function Ut(t){return"unavailable"===t||"unknown"===t}Ot.styles=s`
    :host {
      display: block;
    }

    .modal-overlay {
      position: fixed;
      top: 0;
      left: 0;
      right: 0;
      bottom: 0;
      background: rgba(0, 0, 0, 0.5);
      display: flex;
      align-items: center;
      justify-content: center;
      z-index: 1000;
      padding: 16px;
    }

    .modal-box {
      background: var(--card-background-color, #fff);
      border-radius: 8px;
      padding: 24px;
      width: 100%;
      box-shadow: 0 8px 32px rgba(0, 0, 0, 0.2);
    }

    .modal-box[data-size='sm'] {
      max-width: 400px;
    }

    .modal-box[data-size='lg'] {
      max-width: 600px;
      max-height: 90vh;
      overflow-y: auto;
      border-radius: 12px;
    }

    h2 {
      margin: 0 0 16px 0;
      font-weight: 500;
      color: var(--primary-text-color);
    }

    .modal-box[data-size='sm'] h2 {
      font-size: 18px;
    }

    .modal-box[data-size='lg'] h2 {
      font-size: 20px;
      margin-bottom: 24px;
    }

    .modal-footer {
      display: flex;
      justify-content: flex-end;
      gap: 8px;
      margin-top: 24px;
    }

    .modal-box[data-size='lg'] .modal-footer {
      padding-top: 16px;
      border-top: 1px solid var(--divider-color, #e0e0e0);
    }

    ::slotted(p) {
      margin: 0 0 24px 0;
      color: var(--secondary-text-color);
      line-height: 1.5;
    }

    /* Focus sentinels are visually hidden but keep their place in the focus
     * order. When tab focus reaches them, the @focus handlers redirect into
     * the first/last real focusable so focus stays trapped inside the modal. */
    .focus-sentinel {
      position: absolute;
      width: 1px;
      height: 1px;
      overflow: hidden;
      opacity: 0;
      pointer-events: none;
    }

    .modal-box:focus {
      outline: none;
    }
  `,t([pt({type:String})],Ot.prototype,"heading",void 0),t([pt({type:String})],Ot.prototype,"variant",void 0),t([pt({type:String})],Ot.prototype,"size",void 0),t([pt({type:Boolean,attribute:"dismiss-on-overlay"})],Ot.prototype,"dismissOnOverlay",void 0),t([pt({type:Boolean,attribute:"dismiss-on-escape"})],Ot.prototype,"dismissOnEscape",void 0),t([ut()],Ot.prototype,"_hasFooterContent",void 0),Ot=t([ct("abode-modal")],Ot);const Ht=["standby","home","away"],jt={PANIC:"Panic",SILENT_PANIC:"Silent panic",MEDICAL:"Medical"},Lt={standby:"Standby",home:"Home",away:"Away"};function Bt(t){return t?jt[t]:"Event only"}function Wt(t){const e=Ht.filter(e=>t.modes.includes(e)).map(t=>Lt[t]).join(", ");return`${Bt(t.alarm_type)} · ${e}`}const qt=["mon","tue","wed","thu","fri","sat","sun"];let Vt=class extends nt{constructor(){super(...arguments),this.selected=[],this.disabled=!1}_toggle(t){if(this.disabled)return;const e=this.selected.includes(t)?this.selected.filter(e=>e!==t):[...this.selected,t];this.dispatchEvent(new CustomEvent("change",{detail:{selected:e},bubbles:!0,composed:!0}))}render(){return B`
      <div class="chips" role="group" aria-label="Weekdays">
        ${qt.map(t=>B`
            <button
              type="button"
              class="chip ${this.selected.includes(t)?"active":""}"
              ?disabled=${this.disabled}
              aria-pressed=${this.selected.includes(t)?"true":"false"}
              aria-label=${this._fullName(t)}
              title=${this._fullName(t)}
              @click=${()=>this._toggle(t)}
            >
              ${this._label(t)}
            </button>
          `)}
      </div>
    `}_label(t){return{mon:"M",tue:"T",wed:"W",thu:"T",fri:"F",sat:"S",sun:"S"}[t]}_fullName(t){return{mon:"Monday",tue:"Tuesday",wed:"Wednesday",thu:"Thursday",fri:"Friday",sat:"Saturday",sun:"Sunday"}[t]}};Vt.styles=s`
    :host {
      display: block;
    }

    .chips {
      display: flex;
      flex-wrap: wrap;
      gap: 4px;
    }

    .chip {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 44px;
      height: 44px;
      padding: 0;
      border-radius: 50%;
      border: 1px solid var(--divider-color, #e0e0e0);
      background: var(--secondary-background-color, #f5f5f5);
      color: var(--secondary-text-color);
      font-size: 12px;
      font-weight: 500;
      cursor: pointer;
      transition:
        background 0.15s,
        color 0.15s,
        border-color 0.15s;
    }

    .chip.active {
      background: var(--primary-color, #03a9f4);
      color: white;
      border-color: var(--primary-color, #03a9f4);
    }

    .chip:focus-visible {
      outline: 2px solid var(--primary-color, #03a9f4);
      outline-offset: 2px;
    }

    .chip:disabled {
      opacity: 0.5;
      cursor: not-allowed;
    }

    .chip:not(:disabled):hover:not(.active) {
      background: var(--primary-color, #03a9f4);
      color: white;
      border-color: var(--primary-color, #03a9f4);
      opacity: 0.7;
    }
  `,t([pt({type:Array})],Vt.prototype,"selected",void 0),t([pt({type:Boolean})],Vt.prototype,"disabled",void 0),Vt=t([ct("abode-day-chip-picker")],Vt);const Kt=s`
  input[type='checkbox'],
  input[type='radio'] {
    --abode-control-fill: var(--ha-color-fill-primary-loud-resting, #009ac7);
    appearance: none;
    flex: none;
    display: inline-grid;
    place-content: center;
    width: 16px;
    height: 16px;
    margin: 0;
    border: 2px solid var(--ha-color-border-neutral-normal, #989898);
    border-radius: 2px;
    background: var(--card-background-color, #fff);
    cursor: pointer;
  }

  input[type='radio'] {
    border-radius: 50%;
  }

  input[type='checkbox']:checked,
  input[type='checkbox']:indeterminate,
  input[type='radio']:checked {
    border-color: var(--abode-control-fill);
    background: var(--abode-control-fill);
  }

  input[type='radio']:checked {
    box-shadow: inset 0 0 0 3px var(--card-background-color, #fff);
  }

  input[type='checkbox']::before {
    content: '';
    width: 0.65em;
    height: 0.65em;
    background: var(--ha-color-on-primary-loud, #fff);
    transform: scale(0);
  }

  input[type='checkbox']:checked::before {
    clip-path: polygon(14% 44%, 0 65%, 50% 100%, 100% 16%, 80% 0%, 43% 62%);
    transform: scale(1);
  }

  input[type='checkbox']:indeterminate::before {
    clip-path: inset(40% 0);
    transform: scale(1);
  }

  input[type='checkbox']:focus-visible,
  input[type='radio']:focus-visible {
    outline: 2px solid var(--primary-color, #03a9f4);
    outline-offset: 2px;
  }

  input[type='checkbox']:disabled,
  input[type='radio']:disabled {
    cursor: default;
    opacity: 0.5;
  }

  /* Forced colors repaint backgrounds and drop box-shadow, hiding the
     checked state; native controls handle that mode themselves. */
  @media (forced-colors: active) {
    input[type='checkbox'],
    input[type='radio'] {
      appearance: auto;
    }

    input[type='checkbox']::before {
      content: none;
    }
  }
`;let Gt=class extends nt{constructor(){super(...arguments),this.canEdit=!1,this._editing=!1,this._draft=null,this._error=null,this._saving=!1}connectedCallback(){super.connectedCallback(),""===this.schedule?.id&&this._startEdit()}_startEdit(){this._editing=!0,this._draft={name:this.schedule.name,weekdays:[...this.schedule.weekdays],arm_time:this.schedule.arm_time,disarm_time:this.schedule.disarm_time,enabled:this.schedule.enabled},this._error=null}_cancel(){this._saving=!1,""!==this.schedule.id?(this._editing=!1,this._draft=null,this._error=null):this.dispatchEvent(new CustomEvent("cancel-new",{detail:{},bubbles:!0,composed:!0}))}_validate(t){return 0===t.weekdays.length?"Pick at least one weekday":t.arm_time===t.disarm_time?"Arm and disarm times must differ":/^([01]\d|2[0-3]):[0-5]\d$/.test(t.arm_time)?/^([01]\d|2[0-3]):[0-5]\d$/.test(t.disarm_time)?(t.name?.length??0)>100?"Name too long (max 100)":null:"Invalid disarm time":"Invalid arm time"}_save(){if(!this._draft)return;const t=this._validate(this._draft);t?this._error=t:(this._error=null,this._saving=!0,this.dispatchEvent(new CustomEvent("save",{detail:{id:this.schedule.id,data:{...this._draft}},bubbles:!0,composed:!0})))}_delete(){this.dispatchEvent(new CustomEvent("delete",{detail:{id:this.schedule.id},bubbles:!0,composed:!0}))}_onDaysChange(t){if(!this._draft)return;const{selected:e}=t.detail;this._draft={...this._draft,weekdays:e},this._error=null}_onArmTimeChange(t){this._draft&&(this._draft={...this._draft,arm_time:t.target.value},this._error=null)}_onDisarmTimeChange(t){this._draft&&(this._draft={...this._draft,disarm_time:t.target.value},this._error=null)}_onNameChange(t){this._draft&&(this._draft={...this._draft,name:t.target.value})}_onEnabledChange(t){this._draft&&(this._draft={...this._draft,enabled:t.target.checked})}render(){return this._editing&&this._draft?this._renderEditMode(this._draft):this._renderViewMode()}_renderViewMode(){const t=this.schedule,e=!t.enabled;return B`
      <div class="row">
        <div class="view-row ${e?"disabled":""}">
          <abode-day-chip-picker .selected=${t.weekdays} .disabled=${!0}></abode-day-chip-picker>
          <span class="time-display">${t.arm_time} → ${t.disarm_time}</span>
          ${t.name?B`<span class="row-name">${t.name}</span>`:q}
          ${t.last_error?B`<span class="error-badge" title=${t.last_error}>⚠ Error</span>`:q}
          <span class="spacer"></span>
          <label class="enable-toggle" title=${t.enabled?"Enabled":"Disabled"}>
            <input
              type="checkbox"
              .checked=${t.enabled}
              ?disabled=${!this.canEdit}
              aria-label=${t.enabled?"Enabled":"Disabled"}
              @change=${this._onViewEnabledChange}
            />
            ${t.enabled?"Enabled":"Disabled"}
          </label>
          ${this.canEdit?B`
                <button
                  type="button"
                  class="icon-button"
                  aria-label="Edit schedule"
                  title="Edit"
                  @click=${this._startEdit}
                >
                  <ha-icon icon="mdi:pencil-outline"></ha-icon>
                </button>
                <button
                  type="button"
                  class="icon-button delete"
                  aria-label="Delete schedule"
                  title="Delete"
                  @click=${this._delete}
                >
                  <ha-icon icon="mdi:trash-can-outline"></ha-icon>
                </button>
              `:q}
        </div>
      </div>
    `}_onViewEnabledChange(t){if(!this.canEdit)return;const e=t.target.checked;this.dispatchEvent(new CustomEvent("save",{detail:{id:this.schedule.id,data:{name:this.schedule.name,weekdays:[...this.schedule.weekdays],arm_time:this.schedule.arm_time,disarm_time:this.schedule.disarm_time,enabled:e}},bubbles:!0,composed:!0}))}_renderEditMode(t){return B`
      <div class="row">
        <div class="edit-form">
          <div class="form-row">
            <abode-day-chip-picker
              .selected=${t.weekdays}
              @change=${this._onDaysChange}
            ></abode-day-chip-picker>
          </div>
          <div class="form-row">
            <label>Arm</label>
            <input
              type="time"
              class="time-input"
              .value=${t.arm_time}
              @change=${this._onArmTimeChange}
              aria-label="Arm time"
            />
            <span class="arrow">→</span>
            <label>Disarm</label>
            <input
              type="time"
              class="time-input"
              .value=${t.disarm_time}
              @change=${this._onDisarmTimeChange}
              aria-label="Disarm time"
            />
          </div>
          <div class="form-row">
            <label>Name</label>
            <input
              type="text"
              class="name-input"
              .value=${t.name??""}
              placeholder="Optional label"
              maxlength="100"
              @input=${this._onNameChange}
              aria-label="Schedule name"
            />
          </div>
          <div class="form-row">
            <label class="enable-toggle">
              <input
                type="checkbox"
                .checked=${t.enabled??!0}
                @change=${this._onEnabledChange}
                aria-label="Enabled"
              />
              Enabled
            </label>
          </div>
          ${this._error?B`<div class="validation-error" role="alert">${this._error}</div>`:q}
          <div class="form-actions">
            <button
              type="button"
              class="btn primary"
              ?disabled=${this._saving}
              @click=${this._save}
            >
              Save
            </button>
            <button type="button" class="btn secondary" @click=${this._cancel}>Cancel</button>
          </div>
        </div>
      </div>
    `}};Gt.styles=s`
    ${Kt}

    :host {
      display: block;
    }

    .row {
      padding: 10px 0;
      border-bottom: 1px solid var(--divider-color, #e0e0e0);
    }

    .row:last-of-type {
      border-bottom: none;
    }

    .view-row {
      display: flex;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
    }

    .view-row.disabled {
      opacity: 0.5;
    }

    .time-display {
      font-size: 14px;
      color: var(--primary-text-color);
      white-space: nowrap;
    }

    .row-name {
      font-size: 13px;
      color: var(--secondary-text-color);
      font-style: italic;
    }

    .error-badge {
      display: inline-flex;
      align-items: center;
      padding: 2px 6px;
      background: var(--error-color, #f44336);
      color: white;
      border-radius: 10px;
      font-size: 11px;
      gap: 4px;
    }

    .icon-button {
      background: transparent;
      border: none;
      cursor: pointer;
      padding: 4px;
      color: var(--secondary-text-color);
      display: inline-flex;
      align-items: center;
      justify-content: center;
      border-radius: 4px;
      transition:
        color 0.15s,
        background 0.15s;
    }

    .icon-button:hover {
      color: var(--primary-text-color);
      background: var(--secondary-background-color, #f5f5f5);
    }

    .icon-button:focus-visible {
      outline: 2px solid var(--primary-color, #03a9f4);
      outline-offset: 2px;
    }

    .icon-button.delete:hover {
      color: var(--error-color, #f44336);
    }

    .icon-button ha-icon {
      --mdc-icon-size: 20px;
    }

    .spacer {
      flex: 1;
    }

    /* Edit form */
    .edit-form {
      display: flex;
      flex-direction: column;
      gap: 10px;
      padding: 4px 0;
    }

    .form-row {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }

    .form-row label {
      font-size: 13px;
      color: var(--secondary-text-color);
      min-width: 60px;
    }

    .time-input {
      padding: 4px 8px;
      border: 1px solid var(--divider-color, #e0e0e0);
      border-radius: 4px;
      font-size: 14px;
      background: var(--card-background-color, #fff);
      color: var(--primary-text-color);
    }

    .time-input:focus {
      outline: 2px solid var(--primary-color, #03a9f4);
      border-color: transparent;
    }

    .name-input {
      padding: 4px 8px;
      border: 1px solid var(--divider-color, #e0e0e0);
      border-radius: 4px;
      font-size: 14px;
      background: var(--card-background-color, #fff);
      color: var(--primary-text-color);
      width: 180px;
    }

    .name-input:focus {
      outline: 2px solid var(--primary-color, #03a9f4);
      border-color: transparent;
    }

    .arrow {
      color: var(--secondary-text-color);
      font-size: 14px;
    }

    .form-actions {
      display: flex;
      gap: 8px;
      align-items: center;
    }

    .btn {
      padding: 6px 14px;
      border: none;
      border-radius: 4px;
      font-size: 13px;
      font-weight: 500;
      cursor: pointer;
      transition: background 0.15s;
    }

    .btn.primary {
      background: var(--primary-color, #03a9f4);
      color: white;
    }

    .btn.primary:hover:not(:disabled) {
      background: var(--primary-color-dark, #0288d1);
    }

    .btn.primary:disabled {
      opacity: 0.5;
      cursor: not-allowed;
    }

    .btn.secondary {
      background: transparent;
      color: var(--secondary-text-color);
    }

    .btn.secondary:hover {
      background: var(--secondary-background-color, #f5f5f5);
    }

    .btn:focus-visible {
      outline: 2px solid var(--primary-color, #03a9f4);
      outline-offset: 2px;
    }

    .validation-error {
      font-size: 12px;
      color: var(--error-color, #f44336);
      padding: 2px 0;
    }

    .enable-toggle {
      display: flex;
      align-items: center;
      gap: 6px;
      font-size: 13px;
      cursor: pointer;
    }
  `,t([pt({attribute:!1})],Gt.prototype,"schedule",void 0),t([pt({type:Boolean})],Gt.prototype,"canEdit",void 0),t([ut()],Gt.prototype,"_editing",void 0),t([ut()],Gt.prototype,"_draft",void 0),t([ut()],Gt.prototype,"_error",void 0),t([ut()],Gt.prototype,"_saving",void 0),Gt=t([ct("abode-schedule-row")],Gt);let Jt=class extends nt{constructor(){super(...arguments),this._schedules=[],this._loading=!0,this._error=null,this._newRow=null,this._confirmDeleteId=null,this._abort=null}connectedCallback(){super.connectedCallback(),this._load()}disconnectedCallback(){this._abort?.abort(),this._abort=null,super.disconnectedCallback()}get _isAdmin(){return Boolean(this.hass.user?.is_admin)}async _load(){this._abort?.abort();const t=new AbortController;this._abort=t;const{signal:e}=t;this._loading=!0,this._error=null;try{const t=await async function(t,e){return(await t.callWS({type:"abode_security/schedules/list",entry_id:e})).schedules}(this.hass,this.entryId);if(e.aborted)return;this._schedules=t}catch(t){if(e.aborted)return;this._error=t instanceof Error?t.message:"Failed to load schedules"}finally{e.aborted||(this._loading=!1)}}_addNewRow(){this._newRow={id:"",name:"",weekdays:[],arm_time:"22:00",disarm_time:"06:00",enabled:!0,created_at:"",last_armed_at:null,last_disarmed_at:null,last_skip_reason:null,last_error:null}}async _onSave(t){const{id:e,data:o}=t.detail;this._error=null;try{if(e){const t=await async function(t,e,o){const{id:r,...i}=o;return t.callWS({type:"abode_security/schedules/update",entry_id:e,schedule_id:r,...i})}(this.hass,this.entryId,{id:e,...o});this._schedules=this._schedules.map(o=>o.id===e?t:o)}else{const t=await async function(t,e,o){return t.callWS({type:"abode_security/schedules/create",entry_id:e,...o})}(this.hass,this.entryId,o);this._schedules=[...this._schedules,t],this._newRow=null}}catch(t){this._error=t instanceof Error?t.message:"Failed to save schedule"}}_onDeleteRequest(t){const{id:e}=t.detail;this._confirmDeleteId=e}async _confirmDelete(){const t=this._confirmDeleteId;if(t){this._confirmDeleteId=null,this._error=null;try{await async function(t,e,o){await t.callWS({type:"abode_security/schedules/delete",entry_id:e,schedule_id:o})}(this.hass,this.entryId,t),this._schedules=this._schedules.filter(e=>e.id!==t)}catch(t){this._error=t instanceof Error?t.message:"Failed to delete schedule"}}}render(){return B`
      <section
        aria-labelledby="schedules-heading"
        @save=${this._onSave}
        @delete=${this._onDeleteRequest}
        @cancel-new=${()=>{this._newRow=null}}
      >
        <h2 id="schedules-heading" class="section-heading">Home schedules</h2>

        ${this._loading?B`<div class="loading">Loading…</div>`:q}
        ${this._error?B`<div role="alert" class="error-banner">${this._error}</div>`:q}
        ${this._loading||0!==this._schedules.length||this._newRow?q:B`<p class="empty-state">No schedules yet. Add one to arm Home automatically.</p>`}
        ${this._schedules.map(t=>B`
            <abode-schedule-row .schedule=${t} .canEdit=${this._isAdmin}></abode-schedule-row>
          `)}
        ${this._newRow?B`
              <abode-schedule-row .schedule=${this._newRow} .canEdit=${!0}></abode-schedule-row>
            `:q}
        ${this._isAdmin&&!this._newRow?B` <button class="add-button" @click=${this._addNewRow}>+ Add schedule</button> `:q}
      </section>

      ${this._confirmDeleteId?this._renderDeleteConfirm():q}
    `}_renderDeleteConfirm(){return B`
      <abode-modal
        heading="Delete schedule?"
        variant="alertdialog"
        @dismiss=${()=>{this._confirmDeleteId=null}}
      >
        <p>
          This will stop the automatic arming at the configured times. The action does not affect
          the current panel state.
        </p>
        <button
          slot="footer"
          class="dialog-button cancel"
          @click=${()=>{this._confirmDeleteId=null}}
        >
          Cancel
        </button>
        <button slot="footer" class="dialog-button danger" @click=${this._confirmDelete}>
          Delete
        </button>
      </abode-modal>
    `}};Jt.styles=s`
    :host {
      display: block;
      margin-top: 24px;
    }

    .section-heading {
      font-size: 16px;
      font-weight: 500;
      color: var(--primary-text-color);
      margin: 0 0 12px 0;
    }

    .loading {
      color: var(--secondary-text-color);
      font-size: 14px;
    }

    .error-banner {
      padding: 10px 14px;
      background: var(--error-color, #f44336);
      color: white;
      border-radius: 4px;
      font-size: 14px;
      margin-bottom: 12px;
    }

    .empty-state {
      color: var(--secondary-text-color);
      font-size: 14px;
      font-style: italic;
      padding: 8px 0;
    }

    .add-button {
      margin-top: 12px;
      padding: 6px 14px;
      border: 1px solid var(--primary-color, #03a9f4);
      border-radius: 4px;
      background: transparent;
      color: var(--primary-color, #03a9f4);
      font-size: 13px;
      font-weight: 500;
      cursor: pointer;
      transition:
        background 0.15s,
        color 0.15s;
    }

    .add-button:hover {
      background: var(--primary-color, #03a9f4);
      color: white;
    }

    .add-button:focus-visible {
      outline: 2px solid var(--primary-color, #03a9f4);
      outline-offset: 2px;
    }

    /* Confirm-delete dialog buttons */
    .dialog-button {
      padding: 8px 16px;
      border: none;
      border-radius: 4px;
      font-size: 14px;
      font-weight: 500;
      cursor: pointer;
      transition: background 0.15s;
    }

    .dialog-button.cancel {
      background: transparent;
      color: var(--secondary-text-color);
    }

    .dialog-button.cancel:hover {
      background: var(--secondary-background-color);
    }

    .dialog-button.danger {
      background: var(--error-color, #f44336);
      color: white;
    }

    .dialog-button.danger:hover {
      background: var(--error-color, #f44336);
      opacity: 0.85;
    }

    .dialog-button:focus-visible {
      outline: 2px solid var(--primary-color, #03a9f4);
      outline-offset: 2px;
    }
  `,t([pt({attribute:!1})],Jt.prototype,"hass",void 0),t([pt({attribute:!1})],Jt.prototype,"entryId",void 0),t([ut()],Jt.prototype,"_schedules",void 0),t([ut()],Jt.prototype,"_loading",void 0),t([ut()],Jt.prototype,"_error",void 0),t([ut()],Jt.prototype,"_newRow",void 0),t([ut()],Jt.prototype,"_confirmDeleteId",void 0),Jt=t([ct("abode-schedules-section")],Jt);const Xt={disarmed:"standby",armed_home:"home",armed_away:"away"};let Zt=class extends nt{constructor(){super(...arguments),this.actions=[],this.showHeader=!1,this._modes=[],this._loading=!0,this._error=null,this._panelEntityId=null,this._confirmMode=null,this._targetMode=null,this._setError=null,this._pendingTimer=null,this._abort=null}async connectedCallback(){super.connectedCallback(),await this._loadData()}disconnectedCallback(){this._abort?.abort(),this._abort=null,this._clearPendingTimer(),super.disconnectedCallback()}async _loadData(){this._abort?.abort();const t=new AbortController;this._abort=t;const{signal:e}=t;this._loading=!0,this._error=null;try{const t=await async function(t,e){return t.callWS({type:"abode_security/modes/list",entry_id:e})}(this.hass,this.account.config_entry_id);if(e.aborted)return;this._modes=t.modes,this._panelEntityId=t.panel_entity_id??null}catch(t){if(e.aborted)return;this._error=t instanceof Error?t.message:"Failed to load data"}finally{e.aborted||(this._loading=!1)}}_liveActiveMode(){if(!this._panelEntityId)return null;const t=this.hass.states?.[this._panelEntityId]?.state;return t?Xt[t]??null:null}_activeMode(){const t=this._liveActiveMode();return null!==t?t:this._modes.find(t=>t.active)?.id??null}_clearPendingTimer(){null!==this._pendingTimer&&(clearTimeout(this._pendingTimer),this._pendingTimer=null)}_resetPending(){this._targetMode=null,this._clearPendingTimer()}willUpdate(t){null!==this._targetMode&&this._liveActiveMode()===this._targetMode&&this._resetPending()}_getActionsForMode(t){const e=this.account.config_entry_id;return this.actions.filter(o=>o.targets.some(o=>o.config_entry_id===e&&o.modes.includes(t))).sort((t,e)=>Number(e.enabled)-Number(t.enabled))}_renderActionCountBadge(t){const e=t.action_count,o=t.disabled_action_count??0;return e>0&&o>0?B`<span class="badge">${e} active, ${o} disabled</span>`:0===e&&o>0?B`<span class="badge">${o} disabled</span>`:B`<span class="badge">${e} ${1===e?"action":"actions"}</span>`}_requestSwitch(t){this._activeMode()===t.id&&null===this._targetMode||(this._setError=null,this._confirmMode=t)}async _confirmSwitch(){if(!this._confirmMode)return;const t=this._confirmMode;this._confirmMode=null,this._targetMode=t.id,this._setError=null,this._clearPendingTimer(),this._pendingTimer=setTimeout(()=>{this._pendingTimer=null,this._targetMode=null},9e4);try{await async function(t,e,o){await t.callWS({type:"abode_security/modes/set",entry_id:e,mode_id:o})}(this.hass,this.account.config_entry_id,t.id)}catch(e){return console.error("Failed to set mode:",e),void(this._targetMode===t.id&&(this._setError="Failed to change mode",this._resetPending()))}}render(){return this._loading?B`<div class="loading">Loading modes...</div>`:this._error?B`<div class="error" role="alert">${this._error}</div>`:B`
      ${this._setError?B`
            <div class="operation-error" role="alert">
              ${this._setError}
              <button
                class="dismiss-error"
                @click=${()=>this._setError=null}
                aria-label="Dismiss error"
              >
                ×
              </button>
            </div>
          `:""}
      ${this.showHeader?this._renderHeader():q}

      <div class="modes-grid">${this._modes.map(t=>this._renderModeCard(t))}</div>

      <abode-schedules-section
        .hass=${this.hass}
        .entryId=${this.account.config_entry_id}
      ></abode-schedules-section>

      ${this._confirmMode?this._renderConfirmDialog(this._confirmMode):""}
    `}_renderHeader(){const{title:t,username:e}=this.account,o=this._panelEntityId,r=this._liveActiveMode(),i=r?this._modes.find(t=>t.id===r)?.name:o?this.hass.states?.[o]?.state:void 0,a=[e,o].filter(Boolean).join(" · ");return B`
      <header class="account-header">
        <div>
          <h2>${t}</h2>
          ${a?B`<div class="account-meta">${a}</div>`:q}
        </div>
        ${i?B`<span class="mode-pill">${i}</span>`:q}
      </header>
    `}_renderConfirmDialog(t){return B`
      <abode-modal
        heading="Switch mode?"
        variant="alertdialog"
        @dismiss=${()=>this._confirmMode=null}
      >
        <p>
          Switch ${this.showHeader?this.account.title:"the system"} to
          <strong>${t.name}</strong>? This changes the live arming state and runs any actions
          configured for this mode.
        </p>
        <button
          slot="footer"
          class="dialog-button cancel"
          @click=${()=>this._confirmMode=null}
        >
          Cancel
        </button>
        <button slot="footer" class="dialog-button primary" @click=${this._confirmSwitch}>
          Switch
        </button>
      </abode-modal>
    `}_renderModeCard(t){const e=this._getActionsForMode(t.id),o=this._activeMode()===t.id,r=this._targetMode===t.id,i=o&&null===this._targetMode;return B`
      <div class="mode-card ${o?"active":""}">
        <div class="mode-header">
          <div class="mode-icon">
            <ha-icon icon=${t.icon}></ha-icon>
          </div>
          <div class="mode-info">
            <h3>${t.name}</h3>
            <div class="badges">
              ${this._renderActionCountBadge(t)}
              ${o?B`<span class="badge active">Active</span>`:""}
            </div>
          </div>
        </div>

        ${e.length>0?B`
              <ul class="action-list" aria-label="Actions for ${t.name} mode">
                ${e.map(t=>B`
                    <li class=${t.enabled?q:"disabled"}>
                      <ha-icon icon="mdi:bell-ring"></ha-icon>
                      ${t.name}
                      ${t.enabled?q:B`<span class="disabled-tag">Disabled</span>`}
                    </li>
                  `)}
              </ul>
            `:B`<div class="empty-actions">No actions configured</div>`}
        ${i?B`<div class="current-mode-label">Current mode</div>`:B`
              <button
                class="switch-button"
                ?disabled=${r}
                aria-label=${this.showHeader?`Switch ${this.account.title} to ${t.name} mode`:`Switch to ${t.name} mode`}
                @click=${()=>this._requestSwitch(t)}
              >
                ${r?`Switching to ${t.name}…`:`Switch to ${t.name}`}
              </button>
            `}
      </div>
    `}};Zt.styles=s`
    :host {
      display: block;
    }

    .account-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 12px;
    }

    .account-header h2 {
      margin: 0;
      font-size: 20px;
      font-weight: 500;
      color: var(--primary-text-color);
    }

    .account-meta {
      font-size: 13px;
      color: var(--secondary-text-color);
      overflow-wrap: anywhere;
    }

    .mode-pill {
      flex-shrink: 0;
      padding: 4px 12px;
      border-radius: 999px;
      font-size: 13px;
      font-weight: 500;
      background: var(--secondary-background-color, #f5f5f5);
      color: var(--primary-text-color);
      text-transform: capitalize;
    }

    .modes-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
      gap: 12px;
    }

    .mode-card {
      background: var(--card-background-color, #fff);
      border-radius: 8px;
      padding: 12px 14px;
      box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
      border: 2px solid transparent;
      transition:
        border-color 0.2s,
        box-shadow 0.2s;
    }

    .mode-card.active {
      border-color: var(--primary-color, #03a9f4);
      box-shadow: 0 4px 12px rgba(3, 169, 244, 0.2);
    }

    .mode-header {
      display: flex;
      align-items: center;
      gap: 10px;
      margin-bottom: 8px;
    }

    .mode-icon {
      width: 36px;
      height: 36px;
      display: flex;
      align-items: center;
      justify-content: center;
      background: var(--primary-color, #03a9f4);
      color: white;
      border-radius: 50%;
    }

    .mode-icon ha-icon {
      --mdc-icon-size: 20px;
    }

    .mode-info h3 {
      margin: 0;
      font-size: 16px;
      font-weight: 500;
      color: var(--primary-text-color);
      text-transform: capitalize;
    }

    .badges {
      display: flex;
      gap: 8px;
      margin-top: 4px;
    }

    .badge {
      display: inline-flex;
      align-items: center;
      padding: 2px 8px;
      background: var(--secondary-background-color, #f5f5f5);
      border-radius: 12px;
      font-size: 12px;
      color: var(--secondary-text-color);
    }

    .badge.active {
      background: var(--primary-color, #03a9f4);
      color: white;
    }

    .action-list {
      margin: 12px 0 0 0;
      padding: 0;
      list-style: none;
    }

    .action-list li {
      padding: 6px 0;
      border-bottom: 1px solid var(--divider-color, #e0e0e0);
      font-size: 13px;
      color: var(--primary-text-color);
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .action-list li:last-child {
      border-bottom: none;
    }

    .action-list li ha-icon {
      --mdc-icon-size: 16px;
      color: var(--secondary-text-color);
    }

    .action-list li.disabled {
      color: var(--secondary-text-color);
      opacity: 0.75;
    }

    .action-list .disabled-tag {
      margin-left: auto;
      padding: 1px 6px;
      background: var(--secondary-background-color, #f5f5f5);
      border-radius: 10px;
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }

    .empty-actions {
      padding: 12px 0;
      color: var(--secondary-text-color);
      font-size: 14px;
      font-style: italic;
    }

    .loading {
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 48px;
      color: var(--secondary-text-color);
    }

    .error {
      padding: 16px;
      background-color: var(--error-color, #f44336);
      color: white;
      border-radius: 4px;
    }

    .operation-error {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 12px 16px;
      background-color: var(--error-color, #f44336);
      color: white;
      border-radius: 4px;
      margin-bottom: 16px;
    }

    .dismiss-error {
      background: transparent;
      border: none;
      color: white;
      font-size: 20px;
      cursor: pointer;
      padding: 0 4px;
      opacity: 0.8;
    }

    .dismiss-error:hover {
      opacity: 1;
    }

    .switch-button {
      width: 100%;
      margin-top: 12px;
      padding: 8px 14px;
      border: 1px solid var(--primary-color, #03a9f4);
      border-radius: 4px;
      background: transparent;
      color: var(--primary-color, #03a9f4);
      font-size: 13px;
      font-weight: 500;
      cursor: pointer;
      transition:
        background 0.2s,
        color 0.2s;
    }

    .switch-button:hover:not(:disabled) {
      background: var(--primary-color, #03a9f4);
      color: white;
    }

    .switch-button:focus-visible {
      outline: 2px solid var(--primary-color, #03a9f4);
      outline-offset: 2px;
    }

    .switch-button:disabled {
      opacity: 0.5;
      cursor: not-allowed;
    }

    .current-mode-label {
      margin-top: 12px;
      padding: 8px 14px;
      text-align: center;
      font-size: 12px;
      color: var(--secondary-text-color);
      font-style: italic;
    }

    /* Confirm dialog button styles — applied to <button slot="footer"> inside <abode-modal>. */
    .dialog-button {
      padding: 8px 16px;
      border: none;
      border-radius: 4px;
      font-size: 14px;
      font-weight: 500;
      cursor: pointer;
      transition: background 0.2s;
    }

    .dialog-button.cancel {
      background: transparent;
      color: var(--secondary-text-color);
    }

    .dialog-button.cancel:hover {
      background: var(--secondary-background-color);
    }

    .dialog-button.primary {
      background: var(--primary-color, #03a9f4);
      color: white;
    }

    .dialog-button.primary:hover {
      background: var(--primary-color-dark, #0288d1);
    }
  `,t([pt({attribute:!1})],Zt.prototype,"hass",void 0),t([pt({attribute:!1})],Zt.prototype,"account",void 0),t([pt({attribute:!1})],Zt.prototype,"actions",void 0),t([pt({type:Boolean})],Zt.prototype,"showHeader",void 0),t([ut()],Zt.prototype,"_modes",void 0),t([ut()],Zt.prototype,"_loading",void 0),t([ut()],Zt.prototype,"_error",void 0),t([ut()],Zt.prototype,"_panelEntityId",void 0),t([ut()],Zt.prototype,"_confirmMode",void 0),t([ut()],Zt.prototype,"_targetMode",void 0),t([ut()],Zt.prototype,"_setError",void 0),Zt=t([ct("abode-account-modes")],Zt);let Qt=class extends nt{constructor(){super(...arguments),this.accounts=null,this._actions=null,this._error=null,this._abort=null}connectedCallback(){super.connectedCallback(),this._loadActions()}disconnectedCallback(){this._abort?.abort(),this._abort=null,super.disconnectedCallback()}async _loadActions(){this._abort?.abort();const t=new AbortController;this._abort=t,this._error=null;try{const e=await mt(this.hass);t.signal.aborted||(this._actions=e)}catch(e){t.signal.aborted||(this._error=gt(e,"Failed to load actions"))}}render(){if(this._error)return B`<div class="error" role="alert">${this._error}</div>`;if(null===this.accounts||null===this._actions)return B`<div class="message">Loading modes...</div>`;if(0===this.accounts.length)return B`<div class="message">No Abode account is loaded.</div>`;const t=this.accounts.length>1;return B`
      <div class="accounts ${t?"multi":""}">
        ${Dt(this.accounts,t=>t.config_entry_id,e=>B`
            <abode-account-modes
              .hass=${this.hass}
              .account=${e}
              .actions=${this._actions}
              .showHeader=${t}
            ></abode-account-modes>
          `)}
      </div>
    `}};Qt.styles=s`
    :host {
      display: block;
    }

    .accounts {
      display: flex;
      flex-direction: column;
      gap: 32px;
    }

    .accounts.multi abode-account-modes + abode-account-modes {
      padding-top: 32px;
      border-top: 1px solid var(--divider-color, #e0e0e0);
    }

    .error {
      padding: 16px;
      background-color: var(--error-color, #f44336);
      color: white;
      border-radius: 4px;
    }

    .message {
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 48px;
      color: var(--secondary-text-color);
    }
  `,t([pt({attribute:!1})],Qt.prototype,"hass",void 0),t([pt({attribute:!1})],Qt.prototype,"accounts",void 0),t([ut()],Qt.prototype,"_actions",void 0),t([ut()],Qt.prototype,"_error",void 0),Qt=t([ct("abode-modes-tab")],Qt);const Yt=["PANIC","SILENT_PANIC","MEDICAL",null];let te=class extends nt{constructor(){super(...arguments),this.extras=[],this.error=null}_emit(t){this.dispatchEvent(new CustomEvent("change",{detail:{...this.value,...t}}))}_toggleMode(t){const e=this.value.modes.includes(t)?this.value.modes.filter(e=>e!==t):Ht.filter(e=>e===t||this.value.modes.includes(e));this._emit({modes:e})}render(){const{title:t,username:e}=this.account,{checked:o,alarm:r,modes:i}=this.value;return B`
      <div class="card ${o?"checked":""}">
        <label class="title">
          <input
            type="checkbox"
            .checked=${o}
            @change=${t=>this._emit({checked:t.target.checked})}
          />
          <span>${t}</span>
          ${e?B`<span class="username">${e}</span>`:q}
        </label>
        <!-- A disabled fieldset disables every control inside it. -->
        <fieldset class="controls" ?disabled=${!o}>
          <fieldset>
            <legend class="group-label">Alarm</legend>
            <div class="options">
              ${Yt.map(t=>B`
                  <label class="alarm-option">
                    <input
                      type="radio"
                      name="alarm"
                      .checked=${r===t}
                      @change=${()=>this._emit({alarm:t})}
                    />
                    ${t?jt[t]:"Event only"}
                  </label>
                `)}
            </div>
          </fieldset>
          <fieldset>
            <legend class="group-label">Only when ${t} is in</legend>
            <div class="options">
              ${Ht.map(t=>B`
                  <button
                    type="button"
                    class="mode-toggle"
                    aria-pressed=${i.includes(t)?"true":"false"}
                    @click=${()=>this._toggleMode(t)}
                  >
                    ${Lt[t]}
                  </button>
                `)}
            </div>
          </fieldset>
        </fieldset>
        ${this.extras.length>0?B`<p class="extras">
              Also triggers: ${this.extras.map(t=>Wt(t)).join("; ")}
            </p>`:q}
        ${this.error?B`<div class="error-text" role="alert">${this.error}</div>`:q}
      </div>
    `}};te.styles=s`
    ${Kt}

    :host {
      display: block;
    }

    .card {
      display: flex;
      flex-direction: column;
      gap: 12px;
      padding: 16px;
      border: 2px solid var(--divider-color, #e0e0e0);
      border-radius: 12px;
    }

    .card.checked {
      border-color: var(--primary-color, #03a9f4);
    }

    .title {
      display: flex;
      align-items: center;
      gap: 10px;
      min-height: 44px;
      font-size: 15px;
      font-weight: 500;
      color: var(--primary-text-color);
      cursor: pointer;
    }

    .title input {
      width: 18px;
      height: 18px;
    }

    .username {
      font-size: 13px;
      font-weight: normal;
      color: var(--secondary-text-color);
      overflow-wrap: anywhere;
    }

    .controls {
      display: flex;
      flex-wrap: wrap;
      gap: 16px 24px;
    }

    fieldset {
      margin: 0;
      padding: 0;
      border: 0;
      min-width: 0;
    }

    .group-label {
      display: block;
      margin-bottom: 6px;
      padding: 0;
      font-size: 12px;
      color: var(--secondary-text-color);
    }

    .options {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }

    .alarm-option {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      min-height: 44px;
      padding: 0 12px;
      border: 1px solid var(--divider-color, #cfd8dc);
      border-radius: 999px;
      font-size: 13px;
      color: var(--primary-text-color);
      cursor: pointer;
    }

    .mode-toggle {
      min-height: 44px;
      padding: 0 14px;
      border: 1px solid var(--divider-color, #cfd8dc);
      border-radius: 999px;
      background: var(--card-background-color, #fff);
      color: var(--primary-text-color);
      font: inherit;
      font-size: 13px;
      cursor: pointer;
    }

    .mode-toggle[aria-pressed='true'] {
      border-color: var(--primary-color, #03a9f4);
      background: rgba(3, 169, 244, 0.12);
    }

    .mode-toggle:focus-visible {
      outline: 2px solid var(--primary-color, #03a9f4);
      outline-offset: 2px;
    }

    fieldset:disabled .alarm-option,
    fieldset:disabled .mode-toggle {
      cursor: default;
      opacity: 0.5;
    }

    .extras {
      margin: 0;
      font-size: 13px;
      color: var(--secondary-text-color);
    }

    .error-text {
      color: var(--error-color, #f44336);
      font-size: 12px;
    }
  `,t([pt({attribute:!1})],te.prototype,"account",void 0),t([pt({attribute:!1})],te.prototype,"value",void 0),t([pt({attribute:!1})],te.prototype,"extras",void 0),t([pt({attribute:!1})],te.prototype,"error",void 0),te=t([ct("abode-target-card")],te);const ee=new Map(["door","window","motion","person","vehicle","animal","object","package","face","visitor","smoke_alarm","co_alarm","speaking","barking","baby_cry","glass_break","siren","smoke","gas","carbon_monoxide","moisture"].map((t,e)=>[t,e]));function oe(t,e){return(ee.get(t)??Number.MAX_SAFE_INTEGER)-(ee.get(e)??Number.MAX_SAFE_INTEGER)||t.localeCompare(e)}const re={door:{on:"open",off:"closed"},window:{on:"open",off:"closed"},garage_door:{on:"open",off:"closed"},opening:{on:"open",off:"closed"},motion:{on:"detected",off:"clear"},occupancy:{on:"detected",off:"clear"},presence:{on:"detected",off:"clear"},moisture:{on:"wet",off:"dry"},smoke:{on:"detected",off:"clear"},gas:{on:"detected",off:"clear"},carbon_monoxide:{on:"detected",off:"clear"},person:{on:"detected",off:"clear"},vehicle:{on:"detected",off:"clear"},animal:{on:"detected",off:"clear"},object:{on:"detected",off:"clear"},package:{on:"detected",off:"clear"},face:{on:"detected",off:"clear"},visitor:{on:"detected",off:"clear"},smoke_alarm:{on:"detected",off:"clear"},co_alarm:{on:"detected",off:"clear"},speaking:{on:"detected",off:"clear"},barking:{on:"detected",off:"clear"},baby_cry:{on:"detected",off:"clear"},glass_break:{on:"detected",off:"clear"},siren:{on:"detected",off:"clear"}},ie={person:"Person detected",vehicle:"Vehicle detected",animal:"Animal detected",object:"Object detected",package:"Package detected",face:"Face detected",visitor:"Visitor",smoke_alarm:"Smoke alarm detected",co_alarm:"CO alarm detected",speaking:"Speaking detected",barking:"Barking detected",baby_cry:"Baby cry detected",glass_break:"Glass break detected",siren:"Siren detected"};let ae=class extends nt{constructor(){super(...arguments),this.action=null,this.accounts=[],this._name="",this._delaySeconds=0,this._selectedSensors=[],this._cards={},this._sensors=null,this._errors={},this._saving=!1,this._loading=!0,this._loadError=null,this._confirmNotificationOnly=!1,this._expandedCategories=new Set,this._sensorSearch="",this._abort=null}async connectedCallback(){super.connectedCallback(),this._confirmNotificationOnly=!1,this._populateForm(),await this._loadEntities()}willUpdate(t){if(!t.has("accounts"))return;const e=this.accounts.filter(t=>!(t.config_entry_id in this._cards));if(0===e.length)return;const o=this._cardSources(),r={...this._cards};for(const{config_entry_id:t}of e){const e=o.get(t);r[t]=e?{checked:!0,alarm:e.alarm_type,modes:[...e.modes]}:{checked:!1,alarm:null,modes:[]}}this._cards=r}disconnectedCallback(){this._abort?.abort(),this._abort=null,super.disconnectedCallback()}async _loadEntities(){this._abort?.abort();const t=new AbortController;this._abort=t;const{signal:e}=t;this._loading=!0,this._loadError=null;try{const t=await async function(t){return(await t.callWS({type:"abode_security/entities/sensors"})).sensors}(this.hass);if(e.aborted)return;if(this._sensors=t,this.action&&this._selectedSensors.length>0){const e=new Set;for(const[o,r]of Object.entries(t))(r??[]).some(t=>this._selectedSensors.includes(t.entity_id))&&e.add(o);this._expandedCategories=e}}catch(t){if(e.aborted)return;this._loadError=t instanceof Error?t.message:"Failed to load sensors"}finally{e.aborted||(this._loading=!1)}}_populateForm(){const t={};for(const e of this.accounts)t[e.config_entry_id]={checked:!this.action&&1===this.accounts.length,alarm:null,modes:[]};if(this.action){this._name=this.action.name,this._delaySeconds=this.action.delay_seconds,this._selectedSensors=[...this.action.sensor_entity_ids];for(const[e,o]of this._cardSources())t[e]={checked:!0,alarm:o.alarm_type,modes:[...o.modes]}}this._cards=t}_cardSources(){const t=new Set(this.accounts.map(t=>t.config_entry_id)),e=new Map;for(const o of this.action?.targets??[])t.has(o.config_entry_id)&&!e.has(o.config_entry_id)&&e.set(o.config_entry_id,o);return e}_keptTargets(){const t=new Set(this._cardSources().values());return(this.action?.targets??[]).filter(e=>!t.has(e))}_cardTarget(t){const e=this._cards[t];return{config_entry_id:t,alarm_type:e.alarm,modes:e.modes}}_buildTargets(){const t=this._cardSources(),e=new Set(t.values()),o=[];for(const t of this.action?.targets??[])e.has(t)?this._cards[t.config_entry_id]?.checked&&o.push(this._cardTarget(t.config_entry_id)):o.push(t);for(const e of this.accounts){const r=e.config_entry_id;!t.has(r)&&this._cards[r]?.checked&&o.push(this._cardTarget(r))}return o}_updateCard(t,e){const o=!this._raisesNoAlarm();this._cards={...this._cards,[t]:e},this._clearError(`card:${t}`),this._clearError("targets"),o&&this._raisesNoAlarm()&&(this._confirmNotificationOnly=!1)}_toggleSensor(t){var e,o;this._selectedSensors=(e=this._selectedSensors,o=t,e.includes(o)?e.filter(t=>t!==o):[...e,o]),this._clearError("sensors")}_openMoreInfo(t,e){e.stopPropagation(),this.dispatchEvent(new CustomEvent("hass-more-info",{detail:{entityId:t},bubbles:!0,composed:!0}))}_isCategorySelected(t,e){if(!this._sensors)return!1;const o=e??this._sensors[t]??[];return 0!==o.length&&o.every(t=>this._selectedSensors.includes(t.entity_id))}_isCategoryPartial(t,e){if(!this._sensors)return!1;const o=e??this._sensors[t]??[];if(0===o.length)return!1;const r=o.filter(t=>this._selectedSensors.includes(t.entity_id));return r.length>0&&r.length<o.length}_toggleCategory(t,e){if(!this._sensors)return;const o=e??this._sensors[t]??[],r=o.map(t=>t.entity_id);if(this._isCategorySelected(t,o))this._selectedSensors=this._selectedSensors.filter(t=>!r.includes(t));else{const t=r.filter(t=>!this._selectedSensors.includes(t));this._selectedSensors=[...this._selectedSensors,...t]}this._clearError("sensors")}_toggleCategoryExpanded(t){const e=new Set(this._expandedCategories);e.has(t)?e.delete(t):e.add(t),this._expandedCategories=e}_clearError(t){if(this._errors[t]){const{[t]:e,...o}=this._errors;this._errors=o}}_validate(){this._errors={},this._name.trim()||(this._errors={...this._errors,name:"Name is required"}),0===this._selectedSensors.length&&(this._errors={...this._errors,sensors:"Select at least one sensor"});const t=this.accounts.filter(t=>this._cards[t.config_entry_id]?.checked);0===this.accounts.length?this._errors={...this._errors,targets:"No Abode account is loaded"}:0===t.length&&(this._errors={...this._errors,targets:"Select at least one panel to trigger"});const e=this._keptTargets();for(const o of t){const t=o.config_entry_id,r=this._cards[t];if(0===r.modes.length)this._errors={...this._errors,[`card:${t}`]:`Pick at least one mode for ${o.title}`};else if(e.some(e=>e.config_entry_id===t&&e.alarm_type===r.alarm)){const e=r.alarm?jt[r.alarm]:"Event only";this._errors={...this._errors,[`card:${t}`]:`${o.title} already triggers ${e}; pick another alarm`}}}return!this._errors.targets&&this._buildTargets().length>8&&(this._errors={...this._errors,targets:"An action can trigger at most 8 targets"}),0===Object.keys(this._errors).length}_raisesNoAlarm(){return this._buildTargets().every(t=>null===t.alarm_type)}async _handleSave(){if(!this._saving&&this._validate())if(!this._raisesNoAlarm()||this._confirmNotificationOnly){this._saving=!0;try{const t={name:this._name.trim(),delay_seconds:this._delaySeconds,sensor_entity_ids:this._selectedSensors,targets:this._buildTargets()};this.action?await bt(this.hass,this.action.id,t):await async function(t,e){return t.callWS({type:"abode_security/actions/create",...e})}(this.hass,t),this.dispatchEvent(new CustomEvent("save"))}catch(t){console.error("Failed to save action:",t),this._errors={...this._errors,form:gt(t,"Failed to save")}}finally{this._saving=!1}}else this._confirmNotificationOnly=!0}_handleCancel(){this.dispatchEvent(new CustomEvent("cancel"))}render(){return B`
      <abode-modal
        heading=${this.action?"Edit Action":"New Action"}
        size="lg"
        @dismiss=${this._handleCancel}
      >
        ${this._loading?B`<div class="loading">Loading...</div>`:this._loadError?this._renderLoadError():this._renderFormBody()}
        ${this._loading||this._loadError?"":this._renderFooter()}
      </abode-modal>
    `}_renderLoadError(){return B`
      <div class="retry-row" role="alert">
        <span class="error-text">${this._loadError}</span>
        <button type="button" @click=${this._loadEntities}>Retry</button>
      </div>
    `}_renderFormBody(){return B`
      <div class="form-group">
        <label for="action-name">Name</label>
        <input
          id="action-name"
          type="text"
          .value=${this._name}
          @input=${t=>{this._name=t.target.value,this._clearError("name")}}
          class=${this._errors.name?"error":""}
          placeholder="Enter action name"
        />
        ${this._errors.name?B`<span class="error-text">${this._errors.name}</span>`:""}
      </div>

      <div class="form-group">
        <label>Delay before triggering</label>
        <div class="delay-control">
          <input
            type="range"
            min="0"
            max="60"
            .value=${String(this._delaySeconds)}
            @input=${t=>{this._delaySeconds=Number(t.target.value)}}
          />
          <span class="delay-value">${this._delaySeconds}s</span>
        </div>
      </div>

      <div class="form-group">
        <label>1. Sensors (any account or integration, at least one)</label>
        ${this._renderSensorSelection()}
        ${this._errors.sensors?B`<span class="error-text">${this._errors.sensors}</span>`:""}
      </div>

      <div class="form-group">
        <label>2. Panels to trigger</label>
        ${this._renderTargets()}
      </div>

      ${this._errors.form?B`<div class="error-text" style="margin-bottom: 16px;">${this._errors.form}</div>`:""}
    `}_renderFooter(){const t=this._confirmNotificationOnly&&this._raisesNoAlarm();return B`
      ${t?B`
            <div slot="footer" class="notify-only-confirm" role="alert">
              <ha-icon icon="mdi:alert" aria-hidden="true"></ha-icon>
              <span>
                No alarm selected — this action will only send a notification. It will
                <strong>not</strong> raise an alarm or contact your monitoring service. Press Save
                again to confirm.
              </span>
            </div>
          `:""}
      <button slot="footer" class="cancel" @click=${this._handleCancel}>Cancel</button>
      <button slot="footer" class="primary" @click=${this._handleSave} ?disabled=${this._saving}>
        ${this._saving?"Saving...":t?"Save anyway":"Save"}
      </button>
    `}_renderSensorSelection(){const t=this._sensors;if(!t)return B`<div class="loading">Loading sensors...</div>`;const e=Object.keys(t).filter(e=>(t[e]??[]).length>0).sort(oe);if(0===e.length)return B`<div class="loading">No sensors available</div>`;const o=this._sensorSearch.trim().toLowerCase(),r=o.length>0,i=t=>Ut(Ft(this.hass,t.entity_id,t.state)),a=e.map(e=>{const a=t[e]??[],s=r?a.filter(t=>t.name.toLowerCase().includes(o)):a,n=s.filter(t=>!i(t)),l=s.filter(t=>i(t)),c=[...n,...l],d=a.filter(i).length;return{category:e,sensors:a,filtered:s,ordered:c,unavailableTotal:d}}).filter(({filtered:t})=>!r||t.length>0),s=B`
      <input
        type="search"
        class="sensor-search"
        aria-label="Search sensors"
        placeholder="Search sensors…"
        autocomplete="off"
        spellcheck="false"
        .value=${this._sensorSearch}
        @input=${t=>{this._sensorSearch=t.target.value}}
      />
    `;return 0===a.length?B`
        ${s}
        <div class="loading">No sensors match “${this._sensorSearch}”</div>
      `:B`
      ${s}
      <div class="sensor-categories">
        ${a.map(({category:t,sensors:e,filtered:o,ordered:i,unavailableTotal:a},s)=>{const n=`sensor-cat-${s}-${t.replace(/[^A-Za-z0-9_-]/g,"-")}`,l=ie[t]??t.replace(/_/g," "),c=r||this._expandedCategories.has(t),d=o.length===e.length?`(${e.length})`:`(${o.length}/${e.length})`,h=a>0?B` <span class="unavailable-count">${a} unavailable</span>`:q;return B`
              <div class="category">
                <div
                  class="category-header"
                  @click=${()=>this._toggleCategory(t,o)}
                >
                  <input
                    type="checkbox"
                    .checked=${this._isCategorySelected(t,o)}
                    .indeterminate=${this._isCategoryPartial(t,o)}
                    @click=${t=>t.stopPropagation()}
                    @change=${()=>this._toggleCategory(t,o)}
                  />
                  <span>${l} ${d}${h}</span>
                  ${r?null:B`
                        <button
                          type="button"
                          class="disclosure"
                          aria-expanded=${c?"true":"false"}
                          aria-controls=${c?n:q}
                          aria-label=${c?`Collapse ${l}`:`Expand ${l}`}
                          @click=${e=>{e.stopPropagation(),this._toggleCategoryExpanded(t)}}
                        >
                          <span aria-hidden="true">▸</span>
                        </button>
                      `}
                </div>
                ${c?B`
                      <div id=${n} class="category-items">
                        ${i.map(e=>this._renderSensorRow(e,t))}
                      </div>
                    `:null}
              </div>
            `})}
      </div>
    `}_renderSensorRow(t,e){const o=Ft(this.hass,t.entity_id,t.state),r=Ut(o),i=r?"unavailable":"on"===o?"on":"off",a=function(t,e){if(Ut(t))return"unavailable";const o=re[e];return o?"on"===t?o.on:"off"===t?o.off:t:t}(o,e);return B`
      <div class="sensor-row ${r?"unavailable":""}">
        <label>
          <input
            type="checkbox"
            .checked=${this._selectedSensors.includes(t.entity_id)}
            @change=${()=>this._toggleSensor(t.entity_id)}
          />
          <span class="entity-label">
            <span class="entity-name">${t.name}</span>
            ${t.source?B`<span class="source-tag">${t.source}</span>`:q}
          </span>
          <!-- Area column always rendered (even when empty) so the
               state-pill column lines up across rows that do and don't
               have an area assigned. Empty cells get aria-hidden="true"
               so screen readers skip them — the cell exists only for
               layout, not for semantics. ARIA attributes are enumerated
               (string "true"/"false"), not HTML boolean attributes, so
               we set the value explicitly when needed and omit the
               attribute entirely via Lit's nothing sentinel otherwise. -->
          <span class="entity-area" aria-hidden=${t.area?q:"true"}>
            ${t.area??q}
          </span>
          <span class="state-pill ${i}" aria-label="${t.name} state: ${a}">
            ${r?B`<ha-icon icon="mdi:alert-circle-outline" aria-hidden="true"></ha-icon>`:q}
            ${a}
          </span>
        </label>
        <button
          type="button"
          class="info-button"
          aria-label="More info for ${t.name}"
          title="More info"
          @click=${e=>this._openMoreInfo(t.entity_id,e)}
        >
          <ha-icon icon="mdi:information-outline"></ha-icon>
        </button>
      </div>
    `}_renderTargets(){const t=this._keptTargets(),e=new Set(this.accounts.map(t=>t.config_entry_id)),o=t.filter(t=>!e.has(t.config_entry_id));return B`
      ${o.length>0?B`
            <ul class="unavailable-targets" aria-label="Targets on accounts that aren't loaded">
              ${o.map(t=>B`<li>Unavailable account · ${Wt(t)}</li>`)}
            </ul>
          `:q}
      <div class="target-cards">
        ${this.accounts.map(e=>{const o=e.config_entry_id;return B`
            <abode-target-card
              .account=${e}
              .value=${this._cards[o]}
              .extras=${t.filter(t=>t.config_entry_id===o)}
              .error=${this._errors[`card:${o}`]??null}
              @change=${t=>this._updateCard(o,t.detail)}
            ></abode-target-card>
          `})}
      </div>
      ${this.accounts.length>1?B`<p class="hint">
            Each panel is checked on its own: if one panel's mode doesn't match, only that panel is
            skipped.
          </p>`:q}
      ${this._errors.targets?B`<span class="error-text" role="alert">${this._errors.targets}</span>`:q}
    `}};ae.styles=s`
    ${Kt}

    :host {
      display: block;
    }

    .form-group {
      margin-bottom: 20px;
    }

    .form-group label {
      display: block;
      font-size: 14px;
      font-weight: 500;
      color: var(--primary-text-color);
      margin-bottom: 8px;
    }

    .form-group input[type='text'] {
      width: 100%;
      padding: 12px;
      border: 1px solid var(--divider-color, #e0e0e0);
      border-radius: 4px;
      font-size: 14px;
      color: var(--primary-text-color);
      background: var(--card-background-color, #fff);
      box-sizing: border-box;
    }

    .form-group input[type='text']:focus {
      outline: none;
      border-color: var(--primary-color, #03a9f4);
      box-shadow: 0 0 0 2px rgba(3, 169, 244, 0.2);
    }

    .form-group input[type='text'].error {
      border-color: var(--error-color, #f44336);
    }

    .error-text {
      display: block;
      color: var(--error-color, #f44336);
      font-size: 12px;
      margin-top: 4px;
    }

    .delay-control {
      display: flex;
      align-items: center;
      gap: 16px;
    }

    .delay-control input[type='range'] {
      flex: 1;
      height: 4px;
      accent-color: var(--primary-color, #03a9f4);
    }

    .delay-value {
      min-width: 50px;
      text-align: right;
      font-size: 14px;
      color: var(--primary-text-color);
    }

    .sensor-search {
      width: 100%;
      padding: 8px 12px;
      margin-bottom: 8px;
      border: 1px solid var(--divider-color, #e0e0e0);
      border-radius: 4px;
      font-size: 13px;
      color: var(--primary-text-color);
      background: var(--card-background-color, #fff);
      box-sizing: border-box;
    }

    .sensor-search:focus {
      outline: none;
      border-color: var(--primary-color, #03a9f4);
      box-shadow: 0 0 0 2px rgba(3, 169, 244, 0.2);
    }

    .sensor-categories {
      display: flex;
      flex-direction: column;
      gap: 12px;
      max-height: 200px;
      overflow-y: auto;
      border: 1px solid var(--divider-color, #e0e0e0);
      border-radius: 4px;
      padding: 12px;
    }

    .category {
      border-bottom: 1px solid var(--divider-color, #e0e0e0);
      padding-bottom: 12px;
    }

    .category:last-child {
      border-bottom: none;
      padding-bottom: 0;
    }

    .category-header {
      display: flex;
      align-items: center;
      gap: 8px;
      font-weight: 500;
      text-transform: capitalize;
      margin-bottom: 8px;
      cursor: pointer;
    }

    .category-header > span {
      flex: 1;
    }

    .disclosure {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 24px;
      height: 24px;
      padding: 0;
      border: none;
      background: transparent;
      color: var(--secondary-text-color, #757575);
      font-size: 12px;
      line-height: 1;
      cursor: pointer;
      transition: transform 0.15s;
    }

    .disclosure[aria-expanded='true'] {
      transform: rotate(90deg);
    }

    .disclosure:focus-visible {
      outline: 2px solid var(--primary-color, #03a9f4);
      outline-offset: 2px;
      border-radius: 2px;
    }

    .category-items {
      display: flex;
      flex-direction: column;
      gap: 4px;
      padding-left: 24px;
    }

    .category-items label {
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: 13px;
      font-weight: normal;
      cursor: pointer;
    }

    .category-items input[type='checkbox'] {
      width: 14px;
      height: 14px;
    }

    .category-items .entity-area {
      font-size: 12px;
      color: var(--secondary-text-color, #757575);
    }

    /* Row layout: a flex row that puts the info button on the right
     * and the clickable label on the left. The label itself is a CSS
     * grid so name, area, and state pill align in columns across rows
     * like a table. Earlier we tried display:contents on the label to
     * make its children direct grid items of .sensor-row, but
     * Chromium's handling of display:contents on form controls is
     * inconsistent (the label loses its implicit click-forwarding to
     * the wrapped <input> under some conditions), which broke the
     * picker. The current shape is dumber and works.
     *
     * Column widths inside the label grid:
     *   checkbox    auto, minimal
     *   name        1fr,  takes remaining space and ellipsis-truncates
     *   area        minmax(0, auto), fits its content (collapses to 0
     *               on rows without an area so the state pill still
     *               aligns one column over)
     *   state pill  minmax(6.5rem, auto) — "unavailable" doesn't force
     *               ellipsis but a short "open" still column-aligns
     *               with longer labels in adjacent rows
     */
    .sensor-row {
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .sensor-row > label {
      flex: 1;
      min-width: 0;
      display: grid;
      grid-template-columns: auto minmax(0, 1fr) minmax(0, auto) minmax(6.5rem, auto);
      align-items: center;
      column-gap: 12px;
      cursor: pointer;
    }

    .sensor-row.unavailable .entity-name {
      text-decoration: line-through;
      opacity: 0.7;
    }

    .entity-label {
      display: flex;
      align-items: center;
      gap: 6px;
      min-width: 0;
    }

    .entity-name {
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      min-width: 0;
    }

    /* State pill — colored dot plus label. Pulls from HA's CSS variable
     * palette where available so it follows light/dark theming. The
     * leading "·" separator from the area column is dropped now that
     * the area sits in its own grid column. */
    .state-pill {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      font-size: 11px;
      color: var(--secondary-text-color, #757575);
      white-space: nowrap;
    }

    .state-pill::before {
      content: '';
      display: inline-block;
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: currentColor;
    }

    .state-pill.on {
      color: var(--state-binary_sensor-active-color, var(--warning-color, #ff9800));
    }

    .state-pill.off {
      color: var(--state-binary_sensor-color, var(--success-color, #4caf50));
    }

    .state-pill.unavailable {
      color: var(--error-color, #f44336);
    }

    .state-pill.unavailable::before {
      /* Hide the dot for unavailable rows — the template renders an
       * <ha-icon> (mdi:alert-circle-outline) in its place. */
      display: none;
    }

    .state-pill.unavailable ha-icon {
      --mdc-icon-size: 14px;
    }

    .info-button {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 24px;
      height: 24px;
      padding: 0;
      border: none;
      background: transparent;
      color: var(--secondary-text-color, #757575);
      cursor: pointer;
      border-radius: 4px;
    }

    .info-button:hover {
      color: var(--primary-text-color);
      background: var(--secondary-background-color, rgba(0, 0, 0, 0.04));
    }

    .info-button:focus-visible {
      outline: 2px solid var(--primary-color, #03a9f4);
      outline-offset: 1px;
    }

    .info-button ha-icon {
      --mdc-icon-size: 18px;
    }

    .category-header .unavailable-count {
      margin-left: 4px;
      font-size: 12px;
      font-weight: normal;
      color: var(--error-color, #f44336);
      text-transform: none;
    }

    /* Responsive grid: ~180px minimum per cell, so the panel auto-fits
     * 2-3 columns on a laptop and falls back to 1 on narrow viewports
     * without a media-query breakpoint. The row gap is tighter than the
     * column gap so columns read as paired up rather than as a single
     * wall of text. */
    /* Sits above the footer buttons and spans the full row so the warning
       reads before the Save button it is guarding. */
    .notify-only-confirm {
      display: flex;
      align-items: flex-start;
      gap: 8px;
      flex: 1 1 100%;
      font-size: 13px;
      line-height: 1.4;
      color: var(--error-color, #db4437);
      background: var(--error-color, #db4437);
      background: color-mix(in srgb, var(--error-color, #db4437) 8%, transparent);
      border: 1px solid var(--error-color, #db4437);
      border-radius: 4px;
      padding: 8px 10px;
      margin-bottom: 8px;
    }

    .notify-only-confirm ha-icon {
      --mdc-icon-size: 18px;
      flex-shrink: 0;
    }

    .target-cards {
      display: flex;
      flex-direction: column;
      gap: 12px;
    }

    .unavailable-targets {
      margin: 0 0 12px;
      padding: 0;
      list-style: none;
      font-size: 13px;
      color: var(--warning-color, #e65100);
    }

    .hint {
      margin: 8px 0 0;
      font-size: 13px;
      color: var(--secondary-text-color);
    }

    .source-tag {
      flex: none;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 500;
      background: var(--secondary-background-color, #eceff1);
      color: var(--primary-text-color);
    }

    /* Footer button styles — applied to <button slot="footer"> inside <abode-modal>.
     * The selector intentionally matches all slot="footer" buttons in this
     * shadow root, which today only exist inside <abode-modal>. */
    button[slot='footer'] {
      padding: 10px 20px;
      border: none;
      border-radius: 4px;
      font-size: 14px;
      font-weight: 500;
      cursor: pointer;
      transition: background 0.2s;
    }

    button[slot='footer'].cancel {
      background: transparent;
      color: var(--secondary-text-color);
    }

    button[slot='footer'].cancel:hover {
      background: var(--secondary-background-color);
    }

    button[slot='footer'].primary {
      background: var(--primary-color, #03a9f4);
      color: white;
    }

    button[slot='footer'].primary:hover:not(:disabled) {
      background: var(--primary-color-dark, #0288d1);
    }

    button[slot='footer'].primary:disabled {
      opacity: 0.5;
      cursor: not-allowed;
    }

    button[slot='footer']:focus-visible {
      outline: 2px solid var(--primary-color);
      outline-offset: 2px;
    }

    .loading {
      text-align: center;
      padding: 24px;
      color: var(--secondary-text-color);
    }

    .retry-row {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 16px;
      padding: 32px 24px;
      text-align: center;
    }

    .retry-row .error-text {
      font-size: 14px;
      margin: 0;
    }

    .retry-row button {
      padding: 10px 20px;
      border: none;
      border-radius: 4px;
      background: var(--primary-color, #03a9f4);
      color: white;
      font-size: 14px;
      font-weight: 500;
      cursor: pointer;
      transition: background 0.2s;
    }

    .retry-row button:hover {
      background: var(--primary-color-dark, #0288d1);
    }

    .retry-row button:focus-visible {
      outline: 2px solid var(--primary-color, #03a9f4);
      outline-offset: 2px;
    }
  `,t([pt({attribute:!1})],ae.prototype,"hass",void 0),t([pt({attribute:!1})],ae.prototype,"action",void 0),t([pt({attribute:!1})],ae.prototype,"accounts",void 0),t([ut()],ae.prototype,"_name",void 0),t([ut()],ae.prototype,"_delaySeconds",void 0),t([ut()],ae.prototype,"_selectedSensors",void 0),t([ut()],ae.prototype,"_cards",void 0),t([ut()],ae.prototype,"_sensors",void 0),t([ut()],ae.prototype,"_errors",void 0),t([ut()],ae.prototype,"_saving",void 0),t([ut()],ae.prototype,"_loading",void 0),t([ut()],ae.prototype,"_loadError",void 0),t([ut()],ae.prototype,"_confirmNotificationOnly",void 0),t([ut()],ae.prototype,"_expandedCategories",void 0),t([ut()],ae.prototype,"_sensorSearch",void 0),ae=t([ct("abode-action-editor")],ae);let se=class extends nt{constructor(){super(...arguments),this.accounts=null,this._actions=[],this._filterEntryId=null,this._loading=!0,this._error=null,this._editingAction=null,this._showEditor=!1,this._confirm=null,this._togglingIds=new Set,this._operationError=null,this._debugLogging=!1,this._copiedId=null,this._abort=null,this._copyResetTimeout=null}async connectedCallback(){super.connectedCallback(),await this._loadData()}disconnectedCallback(){this._abort?.abort(),this._abort=null,null!==this._copyResetTimeout&&(clearTimeout(this._copyResetTimeout),this._copyResetTimeout=null),super.disconnectedCallback()}async _loadData(){this._abort?.abort();const t=new AbortController;this._abort=t;const{signal:e}=t;this._loading=!0,this._error=null;try{const t=await mt(this.hass);if(e.aborted)return;this._actions=t,ft(this.hass).then(t=>{e.aborted||(this._debugLogging=!0===t.debug_logging)}).catch(()=>{})}catch(t){if(e.aborted)return;this._error=t instanceof Error?t.message:"Failed to load actions"}finally{e.aborted||(this._loading=!1)}}async _copyActionId(t){try{await navigator.clipboard.writeText(t.id),this._copiedId=t.id,null!==this._copyResetTimeout&&clearTimeout(this._copyResetTimeout),this._copyResetTimeout=setTimeout(()=>{this._copyResetTimeout=null,this._copiedId===t.id&&(this._copiedId=null)},1500)}catch(t){console.error("Failed to copy action ID:",t),this._operationError="Failed to copy action ID"}}_getRecentTriggers(){return this._actions.filter(t=>t.last_triggered).sort((t,e)=>new Date(e.last_triggered).getTime()-new Date(t.last_triggered).getTime()).slice(0,5)}_formatTime(t){if(!t)return"";const e=new Date(t),o=(new Date).getTime()-e.getTime(),r=Math.floor(o/6e4),i=Math.floor(o/36e5),a=Math.floor(o/864e5);return r<1?"Just now":r<60?`${r}m ago`:i<24?`${i}h ago`:a<7?`${a}d ago`:e.toLocaleDateString()}_addAction(){this._editingAction=null,this._showEditor=!0}_editAction(t){this._editingAction=t,this._showEditor=!0}async _toggleAction(t){const e=t.id;this._togglingIds=new Set([...this._togglingIds,e]),this._operationError=null;try{const o=await bt(this.hass,e,{enabled:!t.enabled});this._actions=this._actions.map(t=>t.id===e?o:t)}catch(e){console.error("Failed to toggle action:",e),this._operationError=`Failed to ${t.enabled?"disable":"enable"} action`}finally{this._togglingIds=new Set([...this._togglingIds].filter(t=>t!==e))}}_requestDelete(t){this._confirm={kind:"delete",action:t}}async _confirmDelete(){if("delete"!==this._confirm?.kind)return;const{action:t}=this._confirm;this._confirm=null,this._operationError=null;try{await async function(t,e){await t.callWS({type:"abode_security/actions/delete",action_id:e})}(this.hass,t.id),this._actions=this._actions.filter(e=>e.id!==t.id)}catch(t){console.error("Failed to delete action:",t),this._operationError="Failed to delete action"}}_requestTest(t){this._confirm={kind:"test",action:t}}async _confirmTest(){if("test"!==this._confirm?.kind)return;const{action:t}=this._confirm;this._confirm=null,this._operationError=null;try{await async function(t,e){await t.callWS({type:"abode_security/actions/test",action_id:e})}(this.hass,t.id)}catch(t){console.error("Failed to test action:",t);const e=t?.message;this._operationError=e?`Failed to test action: ${e}`:"Failed to test action"}}_closeEditor(){this._showEditor=!1,this._editingAction=null}async _handleSave(){this._closeEditor(),await this._loadData()}render(){if(this._loading||null===this.accounts)return B`<div class="loading">Loading actions...</div>`;if(this._error)return B`<div class="error" role="alert">${this._error}</div>`;const t=this._getRecentTriggers(),e=this._activeFilter(),o=e?this._actions.filter(t=>t.targets.some(t=>t.config_entry_id===e)):this._actions;return B`
      ${this._operationError?B`
            <div class="operation-error" role="alert">
              ${this._operationError}
              <button
                class="dismiss-error"
                @click=${()=>this._operationError=null}
                aria-label="Dismiss error"
              >
                ×
              </button>
            </div>
          `:""}

      <div class="actions-header">
        ${this._renderPanelFilter()}
        <button class="add-button" @click=${this._addAction} aria-label="Add new action">
          <ha-icon icon="mdi:plus"></ha-icon>
          Add Action
        </button>
      </div>

      ${0===this._actions.length?B`
            <div class="empty-state">
              <ha-icon icon="mdi:bell-off-outline"></ha-icon>
              <p>No actions configured</p>
              <button class="add-button" @click=${this._addAction}>
                <ha-icon icon="mdi:plus"></ha-icon>
                Create your first action
              </button>
            </div>
          `:0===o.length?B`<div class="filter-empty">No actions trigger this panel.</div>`:B`
              <div class="actions-list" role="list">
                ${Dt(o,t=>t.id,t=>this._renderActionRow(t))}
              </div>
            `}

      <div class="recent-triggers">
        <h3>Recent Triggers</h3>
        ${0===t.length?B`<div class="empty-state" style="padding: 24px;">No recent triggers</div>`:B`
              <div class="trigger-list">
                ${t.map(t=>B`
                    <div class="trigger-item">
                      <div>
                        <span class="trigger-name">${t.name}</span>
                        ${this._renderLastTargets(t)}
                      </div>
                      <span class="trigger-time">${this._formatTime(t.last_triggered)}</span>
                    </div>
                  `)}
              </div>
            `}
      </div>

      ${this._showEditor?B`
            <abode-action-editor
              .hass=${this.hass}
              .action=${this._editingAction}
              .accounts=${this.accounts??[]}
              @save=${this._handleSave}
              @cancel=${this._closeEditor}
            ></abode-action-editor>
          `:""}
      ${"delete"===this._confirm?.kind?this._renderDeleteDialog():""}
      ${"test"===this._confirm?.kind?this._renderTestDialog():""}
    `}_account(t){return this.accounts?.find(e=>e.config_entry_id===t)}_renderLastTargets(t){return t.last_targets?.length?B`
      <ul class="triggers" aria-label="Results">
        ${t.last_targets.map(t=>B`<li class="trigger-chip ${t.outcome}">
              ${this._account(t.config_entry_id)?.title??"Unknown account"} ·
              ${function(t){const e=Bt(t.alarm_type);return"failed"===t.outcome?`${e} failed`:"skipped"!==t.outcome?e:`${e} skipped: ${t.mode?`in ${Lt[t.mode]}`:"panel mode unknown"}`}(t)}
            </li>`)}
      </ul>
    `:""}_activeFilter(){const t=this._filterEntryId;return!t||(this.accounts??[]).length<2?null:this.accounts.some(e=>e.config_entry_id===t)?t:null}_renderPanelFilter(){const t=this.accounts??[];if(t.length<2)return"";const e=this._activeFilter(),o=(t,o)=>B`
      <button
        type="button"
        aria-pressed=${e===t?"true":"false"}
        @click=${()=>this._filterEntryId=t}
      >
        ${o}
      </button>
    `;return B`
      <div class="panel-filter" role="group" aria-label="Filter by panel">
        <span>Panel:</span>
        ${o(null,"All")} ${t.map(t=>o(t.config_entry_id,t.title))}
      </div>
    `}_renderOutcomeBadge(t){if(!t.last_outcome||"armed"===t.last_outcome)return"";if("none"===t.last_outcome)return B`
        <span
          class="outcome-badge notification-only"
          title="This action only sends a notification. It does not raise an alarm or contact monitoring."
        >
          <ha-icon icon="mdi:bell-outline" aria-hidden="true"></ha-icon>
          notification only
        </span>
      `;const e="partial"===t.last_outcome;return B`
      <span
        class="outcome-badge failed"
        title=${e?"Some alarms failed to arm the last time this action fired. Monitoring may not have been contacted.":"The alarm did NOT fire the last time this action ran. Monitoring was not contacted. Check the alarm assigned to this action."}
      >
        <ha-icon icon="mdi:alert-octagon" aria-hidden="true"></ha-icon>
        ${e?"alarm partly failed":"alarm failed"}
      </span>
    `}_renderActionRow(t){const e=this._togglingIds.has(t.id),o=t.sensor_entity_ids.filter(t=>Ut(Ft(this.hass,t))).length,r=t.sensor_entity_ids.length;return B`
      <div class="action-row ${t.enabled?"":"disabled"}" role="listitem">
        <div class="action-info">
          <div class="action-name">${t.name}</div>
          <div class="action-meta">
            <ul class="triggers" aria-label="Triggers">
              ${t.targets.map(t=>{const e=this._account(t.config_entry_id);return B`<li class="trigger-chip ${e?"":"unknown"}">
                  ${e?.title??"Unknown account"} · ${Wt(t)}
                </li>`})}
            </ul>
            ${o>0?B`
                  <span
                    class="stale-warning"
                    title=${1===o?"This sensor won't fire this action until it comes back online.":"These sensors won't fire this action until they come back online."}
                  >
                    <ha-icon icon="mdi:alert" aria-hidden="true"></ha-icon>
                    ${o} of ${r} ${1===r?"sensor":"sensors"}
                    unavailable
                  </span>
                `:""}
            ${this._renderOutcomeBadge(t)}
          </div>
        </div>
        <div class="action-controls">
          <label class="toggle-switch">
            <input
              type="checkbox"
              .checked=${t.enabled}
              .disabled=${e}
              @change=${()=>this._toggleAction(t)}
              aria-label="${t.enabled?"Disable":"Enable"} action"
            />
            <span class="toggle-slider"></span>
          </label>
          ${this._debugLogging?B`
                <button
                  class="icon-button"
                  @click=${()=>this._copyActionId(t)}
                  title=${this._copiedId===t.id?"Copied!":`Copy action ID (${t.id})`}
                  aria-label="Copy action ID"
                >
                  <ha-icon
                    icon=${this._copiedId===t.id?"mdi:check":"mdi:content-copy"}
                  ></ha-icon>
                </button>
              `:""}
          <button
            class="icon-button"
            @click=${()=>this._requestTest(t)}
            title="Test"
            aria-label="Test action"
          >
            <ha-icon icon="mdi:play"></ha-icon>
          </button>
          <button
            class="icon-button"
            @click=${()=>this._editAction(t)}
            title="Edit"
            aria-label="Edit action"
          >
            <ha-icon icon="mdi:pencil"></ha-icon>
          </button>
          <button
            class="icon-button delete"
            @click=${()=>this._requestDelete(t)}
            title="Delete"
            aria-label="Delete action"
          >
            <ha-icon icon="mdi:delete"></ha-icon>
          </button>
        </div>
      </div>
    `}_renderDeleteDialog(){return B`
      <abode-modal
        heading="Delete Action"
        variant="alertdialog"
        @dismiss=${()=>this._confirm=null}
      >
        <p>Delete action "${this._confirm?.action.name}"? This cannot be undone.</p>
        <button slot="footer" class="dialog-button cancel" @click=${()=>this._confirm=null}>
          Cancel
        </button>
        <button slot="footer" class="dialog-button danger" @click=${this._confirmDelete}>
          Delete
        </button>
      </abode-modal>
    `}_renderTestDialog(){return B`
      <abode-modal
        heading="Test Action"
        variant="alertdialog"
        @dismiss=${()=>this._confirm=null}
      >
        <p>
          This will trigger real alarms. Are you sure you want to test
          "${this._confirm?.action.name}"?
        </p>
        <button slot="footer" class="dialog-button cancel" @click=${()=>this._confirm=null}>
          Cancel
        </button>
        <button slot="footer" class="dialog-button primary" @click=${this._confirmTest}>
          Test
        </button>
      </abode-modal>
    `}};se.styles=s`
    :host {
      display: block;
    }

    .actions-header {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 12px;
      margin-bottom: 16px;
    }

    .actions-header .add-button {
      margin-left: auto;
    }

    .filter-empty {
      padding: 24px;
      text-align: center;
      color: var(--secondary-text-color);
    }

    .add-button {
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 8px 16px;
      background: var(--primary-color, #03a9f4);
      color: white;
      border: none;
      border-radius: 4px;
      font-size: 14px;
      font-weight: 500;
      cursor: pointer;
      transition: background 0.2s;
    }

    .add-button:hover {
      background: var(--primary-color-dark, #0288d1);
    }

    .add-button:focus-visible {
      outline: 2px solid var(--primary-color);
      outline-offset: 2px;
    }

    .add-button ha-icon {
      --mdc-icon-size: 18px;
    }

    .actions-list {
      display: flex;
      flex-direction: column;
      gap: 8px;
    }

    .action-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 16px;
      background: var(--card-background-color, #fff);
      border-radius: 8px;
      box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
    }

    .action-row.disabled {
      opacity: 0.6;
    }

    .action-info {
      flex: 1;
      min-width: 0;
    }

    .action-name {
      font-size: 16px;
      font-weight: 500;
      color: var(--primary-text-color);
      margin-bottom: 4px;
    }

    .action-meta {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
    }

    .triggers {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin: 0;
      padding: 0;
      list-style: none;
    }

    .trigger-chip {
      padding: 4px 10px;
      border-radius: 8px;
      font-size: 12px;
      background: rgba(3, 169, 244, 0.12);
      color: var(--primary-text-color);
    }

    .trigger-chip.unknown {
      background: rgba(255, 152, 0, 0.15);
      color: var(--warning-color, #e65100);
    }

    .panel-filter {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
      font-size: 14px;
      color: var(--secondary-text-color);
    }

    .panel-filter button {
      min-height: 44px;
      padding: 0 16px;
      border-radius: 999px;
      border: 1px solid var(--divider-color, #cfd8dc);
      background: var(--card-background-color, #fff);
      color: var(--primary-text-color);
      font: inherit;
      cursor: pointer;
    }

    .panel-filter button[aria-pressed='true'] {
      border-color: var(--primary-color, #03a9f4);
      background: rgba(3, 169, 244, 0.12);
    }

    .panel-filter button:focus-visible {
      outline: 2px solid var(--primary-color, #03a9f4);
      outline-offset: 2px;
    }

    /* Warning chip surfaced when a saved action references an entity
     * that is currently unavailable in hass.states — the trap that
     * caused the "Home Test" bug: UI looked fine but no event could
     * ever fire because the chosen sensors were offline. */
    .stale-warning {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      font-size: 12px;
      color: var(--warning-color, #ff9800);
    }

    .stale-warning ha-icon {
      --mdc-icon-size: 16px;
    }

    .outcome-badge {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      font-size: 12px;
    }

    .outcome-badge ha-icon {
      --mdc-icon-size: 16px;
    }

    /* A security action that promised an alarm and didn't deliver is the
       loudest state this list can show — error red, not warning amber. */
    .outcome-badge.failed {
      color: var(--error-color, #db4437);
      font-weight: 500;
    }

    .outcome-badge.notification-only {
      color: var(--secondary-text-color, #727272);
    }

    .action-controls {
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .icon-button {
      width: 36px;
      height: 36px;
      padding: 0;
      border: none;
      background: transparent;
      border-radius: 50%;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      color: var(--secondary-text-color);
      transition:
        background 0.2s,
        color 0.2s;
    }

    .icon-button:hover {
      background: var(--secondary-background-color, #f5f5f5);
      color: var(--primary-text-color);
    }

    .icon-button:focus-visible {
      outline: 2px solid var(--primary-color);
      outline-offset: 2px;
    }

    .icon-button.delete:hover {
      color: var(--error-color, #f44336);
    }

    .icon-button ha-icon {
      --mdc-icon-size: 20px;
    }

    .empty-state {
      text-align: center;
      padding: 48px;
      color: var(--secondary-text-color);
    }

    .empty-state ha-icon {
      --mdc-icon-size: 48px;
      margin-bottom: 16px;
      opacity: 0.5;
    }

    .empty-state p {
      margin: 0 0 16px 0;
      font-size: 16px;
    }

    .recent-triggers {
      margin-top: 32px;
    }

    .recent-triggers h3 {
      font-size: 16px;
      font-weight: 500;
      color: var(--primary-text-color);
      margin: 0 0 12px 0;
    }

    .trigger-list {
      display: flex;
      flex-direction: column;
      gap: 8px;
    }

    .trigger-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding: 12px 16px;
      background: var(--card-background-color, #fff);
      border-radius: 8px;
      box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05);
    }

    .trigger-name {
      font-size: 14px;
      color: var(--primary-text-color);
    }

    .trigger-item .triggers {
      margin-top: 6px;
    }

    .trigger-chip.skipped {
      background: none;
      box-shadow: inset 0 0 0 1px var(--divider-color, #cfd8dc);
      color: var(--secondary-text-color);
    }

    .trigger-chip.failed {
      background: rgba(244, 67, 54, 0.15);
      color: var(--error-color, #c62828);
    }

    .trigger-time {
      flex-shrink: 0;
      font-size: 12px;
      color: var(--secondary-text-color);
    }

    .loading {
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 48px;
      color: var(--secondary-text-color);
    }

    .error {
      padding: 16px;
      background-color: var(--error-color, #f44336);
      color: white;
      border-radius: 4px;
    }

    .operation-error {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 12px 16px;
      background-color: var(--error-color, #f44336);
      color: white;
      border-radius: 4px;
      margin-bottom: 16px;
    }

    .dismiss-error {
      background: transparent;
      border: none;
      color: white;
      font-size: 20px;
      cursor: pointer;
      padding: 0 4px;
      opacity: 0.8;
    }

    .dismiss-error:hover {
      opacity: 1;
    }

    /* Dialog button styles — applied to <button slot="footer"> inside <abode-modal>. */
    .dialog-button {
      padding: 8px 16px;
      border: none;
      border-radius: 4px;
      font-size: 14px;
      font-weight: 500;
      cursor: pointer;
      transition: background 0.2s;
    }

    .dialog-button.cancel {
      background: transparent;
      color: var(--secondary-text-color);
    }

    .dialog-button.cancel:hover {
      background: var(--secondary-background-color);
    }

    .dialog-button.danger {
      background: var(--error-color, #f44336);
      color: white;
    }

    .dialog-button.danger:hover {
      background: #d32f2f;
    }

    .dialog-button.primary {
      background: var(--primary-color, #03a9f4);
      color: white;
    }

    .dialog-button.primary:hover {
      background: var(--primary-color-dark, #0288d1);
    }

    /* Toggle switch */
    .toggle-switch {
      position: relative;
      width: 40px;
      height: 20px;
    }

    .toggle-switch input {
      opacity: 0;
      width: 0;
      height: 0;
    }

    .toggle-slider {
      position: absolute;
      cursor: pointer;
      top: 0;
      left: 0;
      right: 0;
      bottom: 0;
      background-color: #ccc;
      transition: 0.3s;
      border-radius: 20px;
    }

    .toggle-slider:before {
      position: absolute;
      content: '';
      height: 16px;
      width: 16px;
      left: 2px;
      bottom: 2px;
      background-color: white;
      transition: 0.3s;
      border-radius: 50%;
    }

    .toggle-switch input:checked + .toggle-slider {
      background-color: var(--primary-color, #03a9f4);
    }

    .toggle-switch input:checked + .toggle-slider:before {
      transform: translateX(20px);
    }

    .toggle-switch input:disabled + .toggle-slider {
      opacity: 0.5;
      cursor: not-allowed;
    }

    .toggle-switch input:focus-visible + .toggle-slider {
      outline: 2px solid var(--primary-color);
      outline-offset: 2px;
    }
  `,t([pt({attribute:!1})],se.prototype,"hass",void 0),t([pt({attribute:!1})],se.prototype,"accounts",void 0),t([ut()],se.prototype,"_actions",void 0),t([ut()],se.prototype,"_filterEntryId",void 0),t([ut()],se.prototype,"_loading",void 0),t([ut()],se.prototype,"_error",void 0),t([ut()],se.prototype,"_editingAction",void 0),t([ut()],se.prototype,"_showEditor",void 0),t([ut()],se.prototype,"_confirm",void 0),t([ut()],se.prototype,"_togglingIds",void 0),t([ut()],se.prototype,"_operationError",void 0),t([ut()],se.prototype,"_debugLogging",void 0),t([ut()],se.prototype,"_copiedId",void 0),se=t([ct("abode-actions-tab")],se);const ne=$t(class extends wt{constructor(t){if(super(t),t.type!==vt&&t.type!==_t&&t.type!==xt)throw Error("The `live` directive is not allowed on child or event bindings");if(!(t=>void 0===t.strings)(t))throw Error("`live` bindings can only contain a single expression")}render(t){return t}update(t,[e]){if(e===W||e===q)return e;const o=t.element,r=t.name;if(t.type===vt){if(e===o[r])return W}else if(t.type===xt){if(!!e===o.hasAttribute(r))return W}else if(t.type===_t&&o.getAttribute(r)===e+"")return W;return zt(t),e}});let le=class extends nt{constructor(){super(...arguments),this.selectedCameraEntityId=null,this._cameras=[],this._loading=!0,this._error=null,this._unauthorized=!1,this._retentionDays=null,this._retentionError=null,this._retentionSaving=!1,this._abort=null,this._highlightTimeout=null,this._autoOpenedFor=null}connectedCallback(){super.connectedCallback(),this._loadCameras(),this._loadRetention()}async _loadRetention(){try{const t=await ft(this.hass);this.isConnected&&(this._retentionDays=t.snapshot_retention_days)}catch(t){this.isConnected&&(this._retentionError=gt(t,"Failed to load the snapshot setting"))}}async _saveRetention(t){if(this._retentionSaving)return;const e=Number(t.value);if(!Number.isInteger(e)||e<1||e>365)return this._retentionError="Enter a whole number of days from 1 to 365",void(t.value=String(this._retentionDays));this._retentionError=null,this._retentionSaving=!0;try{const t=await async function(t,e){return t.callWS({type:"abode_security/config/set",...e})}(this.hass,{snapshot_retention_days:e});this._retentionDays=t.snapshot_retention_days}catch(t){this._retentionError=gt(t,"Failed to save the snapshot setting")}finally{this._retentionSaving=!1}}disconnectedCallback(){this._abort?.abort(),this._abort=null,null!==this._highlightTimeout&&(clearTimeout(this._highlightTimeout),this._highlightTimeout=null),super.disconnectedCallback()}updated(t){t.has("selectedCameraEntityId")&&(this._autoOpenedFor=null);(t.has("selectedCameraEntityId")||t.has("_cameras"))&&this.selectedCameraEntityId&&(this._scrollToSelected(),this._maybeAutoOpenMoreInfo())}async _loadCameras(){this._abort?.abort();const t=new AbortController;this._abort=t;const{signal:e}=t;this._loading=!0,this._error=null,this._unauthorized=!1;try{const t=await async function(t){return(await t.callWS({type:"abode_security/entities/cameras"})).cameras}(this.hass);if(e.aborted)return;this._cameras=t}catch(t){if(e.aborted)return;null!==t&&"object"==typeof t&&"code"in t&&"unauthorized"===t.code?this._unauthorized=!0:this._error=t instanceof Error?t.message:"Failed to load cameras"}finally{e.aborted||(this._loading=!1)}}_scrollToSelected(){requestAnimationFrame(()=>{if(!this.selectedCameraEntityId)return;const t=this.shadowRoot?.querySelector(`[data-entity-id="${CSS.escape(this.selectedCameraEntityId)}"]`);t&&(t.scrollIntoView({behavior:"smooth",block:"nearest"}),t.classList.add("highlight"),null!==this._highlightTimeout&&clearTimeout(this._highlightTimeout),this._highlightTimeout=setTimeout(()=>{t.classList.remove("highlight"),this._highlightTimeout=null},1500))})}_maybeAutoOpenMoreInfo(){const t=this.selectedCameraEntityId;t&&this._autoOpenedFor!==t&&this._cameras.some(e=>e.entity_id===t)&&(this._autoOpenedFor=t,this._openMoreInfo(t))}_openMoreInfo(t){this.dispatchEvent(new CustomEvent("hass-more-info",{detail:{entityId:t},bubbles:!0,composed:!0}))}render(){return B`${this._renderRetention()}${this._renderCameras()}`}_renderRetention(){if(null===this._retentionDays&&!this._retentionError)return"";const t=!this.hass.user?.is_admin;return B`
      <div class="retention">
        ${null===this._retentionDays?"":B`
              <label for="retention-days">Keep snapshots for</label>
              <input
                id="retention-days"
                type="number"
                min=${1}
                max=${365}
                step="1"
                .value=${ne(String(this._retentionDays))}
                ?disabled=${t}
                ?readonly=${this._retentionSaving}
                aria-busy=${this._retentionSaving?"true":"false"}
                aria-describedby="retention-unit"
                aria-invalid=${this._retentionError?"true":"false"}
                @change=${t=>this._saveRetention(t.target)}
              />
              <span id="retention-unit">days</span>
            `}
        ${this._retentionError?B`<div class="retention-error" role="alert">${this._retentionError}</div>`:""}
      </div>
    `}_renderCameras(){return this._loading?B`<div class="loading">Loading cameras…</div>`:this._unauthorized?B`
        <div class="empty-state">Admin permissions are required to view the Cameras tab.</div>
      `:this._error?B`
        <div class="error">
          ${this._error}
          <div>
            <button class="retry-button" @click=${()=>this._loadCameras()}>Retry</button>
          </div>
        </div>
      `:0===this._cameras.length?B`<div class="empty-state">No cameras found in Home Assistant.</div>`:B`
      <div class="camera-list">${this._cameras.map(t=>this._renderCard(t))}</div>
    `}_renderCard(t){const e=this.hass.states?.[t.entity_id];return B`
      <div
        class="camera-card"
        data-entity-id=${t.entity_id}
        role="button"
        tabindex="0"
        @click=${()=>this._openMoreInfo(t.entity_id)}
        @keydown=${e=>{"Enter"!==e.key&&" "!==e.key||(e.preventDefault(),this._openMoreInfo(t.entity_id))}}
      >
        <div class="camera-card-header">
          <span class="camera-name">${t.name}</span>
          ${t.area?B`<span class="area-chip">${t.area}</span>`:""}
        </div>
        <ha-camera-stream
          class="camera-stream"
          allow-exoplayer
          muted
          .hass=${this.hass}
          .stateObj=${e}
        ></ha-camera-stream>
      </div>
    `}};var ce;le.styles=s`
    :host {
      display: block;
    }

    .retention {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px 12px;
      margin-bottom: 16px;
      font-size: 14px;
      color: var(--primary-text-color);
    }

    .retention input {
      width: 5em;
      min-height: 44px;
      padding: 0 8px;
      box-sizing: border-box;
      border: 1px solid var(--divider-color, #e0e0e0);
      border-radius: 4px;
      font: inherit;
      color: var(--primary-text-color);
      background: var(--card-background-color, #fff);
    }

    .retention input[aria-invalid='true'] {
      border-color: var(--error-color, #db4437);
    }

    .retention-error {
      flex-basis: 100%;
      font-size: 12px;
      color: var(--error-color, #db4437);
    }

    .loading,
    .empty-state {
      padding: 32px 16px;
      text-align: center;
      color: var(--secondary-text-color, #757575);
    }

    .error {
      padding: 16px;
      color: var(--error-color, #db4437);
    }

    .retry-button {
      margin-top: 8px;
      padding: 8px 16px;
      border: 1px solid var(--primary-color, #03a9f4);
      background: transparent;
      color: var(--primary-color, #03a9f4);
      border-radius: 4px;
      cursor: pointer;
      font-size: 14px;
    }

    .camera-list {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
      gap: 16px;
    }

    .camera-card {
      border: 1px solid var(--divider-color, #e0e0e0);
      border-radius: 8px;
      overflow: hidden;
      background: var(--card-background-color, #fff);
      cursor: pointer;
      transition: box-shadow 0.2s;
    }

    .camera-card:hover {
      box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
    }

    .camera-card.highlight {
      animation: highlight-pulse 1.5s ease-out;
    }

    @keyframes highlight-pulse {
      0% {
        box-shadow: 0 0 0 4px var(--primary-color, #03a9f4);
      }
      100% {
        box-shadow: 0 0 0 0 transparent;
      }
    }

    .camera-card-header {
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 12px 16px;
    }

    .camera-name {
      font-weight: 500;
      flex: 1;
    }

    .area-chip {
      font-size: 11px;
      padding: 2px 8px;
      background: var(--secondary-background-color, #f5f5f5);
      border-radius: 12px;
      color: var(--secondary-text-color, #757575);
    }

    .camera-stream {
      display: block;
      width: 100%;
      min-height: 160px;
      background: #000;
    }
  `,t([pt({attribute:!1})],le.prototype,"hass",void 0),t([pt({attribute:!1})],le.prototype,"selectedCameraEntityId",void 0),t([ut()],le.prototype,"_cameras",void 0),t([ut()],le.prototype,"_loading",void 0),t([ut()],le.prototype,"_error",void 0),t([ut()],le.prototype,"_unauthorized",void 0),t([ut()],le.prototype,"_retentionDays",void 0),t([ut()],le.prototype,"_retentionError",void 0),t([ut()],le.prototype,"_retentionSaving",void 0),le=t([ct("abode-cameras-tab")],le);let de=ce=class extends nt{constructor(){super(...arguments),this._activeTab=ce._initialTabFromUrl(),this._initialCameraSelection=ce._initialCameraFromUrl(),this._accounts=null,this._accountsError=null}static _initialTabFromUrl(){const t=new URLSearchParams(window.location.search).get("tab");return"cameras"===t||"actions"===t?t:"modes"}static _initialCameraFromUrl(){return new URLSearchParams(window.location.search).get("camera")}connectedCallback(){super.connectedCallback(),this._activeTab=ce._initialTabFromUrl(),this._initialCameraSelection=ce._initialCameraFromUrl(),this._loadAccounts()}async _loadAccounts(){this._accountsError=null;try{const t=await async function(t){return(await t.callWS({type:"abode_security/accounts/list"})).accounts}(this.hass);this._accounts=t.filter(t=>t.loaded)}catch(t){this._accountsError=gt(t,"Failed to load Abode accounts"),this._accounts=[]}}_switchTab(t){"cameras"===this._activeTab&&"cameras"!==t&&(this._initialCameraSelection=null),this._activeTab=t}render(){const t="modes"===this._activeTab?"modes-panel":"actions"===this._activeTab?"actions-panel":"cameras-panel",e="modes"===this._activeTab?"modes-tab":"actions"===this._activeTab?"actions-tab":"cameras-tab";return B`
      <div class="panel-content">
        <div class="header">
          <h1>Abode Configuration</h1>
        </div>

        <div class="tab-bar" role="tablist">
          <button
            role="tab"
            id="modes-tab"
            aria-selected=${"modes"===this._activeTab}
            aria-controls="modes-panel"
            class=${"modes"===this._activeTab?"active":""}
            @click=${()=>this._switchTab("modes")}
          >
            Modes
          </button>
          <button
            role="tab"
            id="actions-tab"
            aria-selected=${"actions"===this._activeTab}
            aria-controls="actions-panel"
            class=${"actions"===this._activeTab?"active":""}
            @click=${()=>this._switchTab("actions")}
          >
            Actions
          </button>
          <button
            role="tab"
            id="cameras-tab"
            aria-selected=${"cameras"===this._activeTab}
            aria-controls="cameras-panel"
            class=${"cameras"===this._activeTab?"active":""}
            @click=${()=>this._switchTab("cameras")}
          >
            Cameras
          </button>
        </div>

        ${this._accountsError?B`<div class="error" role="alert">${this._accountsError}</div>`:""}

        <div
          class="tab-content"
          role="tabpanel"
          id=${t}
          aria-labelledby=${e}
        >
          ${"modes"===this._activeTab?B`<abode-modes-tab
                .hass=${this.hass}
                .accounts=${this._accounts}
              ></abode-modes-tab>`:"actions"===this._activeTab?B`<abode-actions-tab
                  .hass=${this.hass}
                  .accounts=${this._accounts}
                ></abode-actions-tab>`:B`<abode-cameras-tab
                  .hass=${this.hass}
                  .selectedCameraEntityId=${this._initialCameraSelection}
                ></abode-cameras-tab>`}
        </div>
      </div>
    `}};de.styles=s`
    :host {
      display: block;
      background-color: var(--primary-background-color);
      color: var(--primary-text-color);
      min-height: 100vh;
    }

    .panel-content {
      max-width: 1200px;
      margin: 0 auto;
      padding: 16px;
    }

    .header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 16px;
    }

    h1 {
      font-size: 24px;
      font-weight: 400;
      margin: 0;
      color: var(--primary-text-color);
    }

    .tab-bar {
      display: flex;
      gap: 4px;
      border-bottom: 1px solid var(--divider-color, #e0e0e0);
      margin-bottom: 16px;
    }

    .tab-bar button {
      padding: 12px 24px;
      border: none;
      background: transparent;
      color: var(--secondary-text-color, #757575);
      font-size: 14px;
      font-weight: 500;
      cursor: pointer;
      border-bottom: 2px solid transparent;
      margin-bottom: -1px;
      transition:
        color 0.2s,
        border-color 0.2s;
    }

    .tab-bar button:hover {
      color: var(--primary-text-color);
    }

    .tab-bar button.active {
      color: var(--primary-color, #03a9f4);
      border-bottom-color: var(--primary-color, #03a9f4);
    }

    .tab-bar button:focus {
      outline: none;
    }

    .tab-bar button:focus-visible {
      outline: 2px solid var(--primary-color, #03a9f4);
      outline-offset: -2px;
    }

    .tab-content {
      min-height: 400px;
    }

    .error {
      padding: 16px;
      margin-bottom: 16px;
      background-color: var(--error-color, #f44336);
      color: white;
      border-radius: 4px;
    }
  `,t([pt({attribute:!1})],de.prototype,"hass",void 0),t([ut()],de.prototype,"_activeTab",void 0),t([ut()],de.prototype,"_initialCameraSelection",void 0),t([ut()],de.prototype,"_accounts",void 0),t([ut()],de.prototype,"_accountsError",void 0),de=ce=t([ct("abode-configuration-panel")],de);export{de as AbodeConfigurationPanel};
