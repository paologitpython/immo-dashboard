// Shaders de la scène. La hauteur, la place et la couleur de chaque commune viennent de la texture uEtat.
const ETAT = /* glsl */ `
  attribute float zone, haut;
  uniform sampler2D uEtat;
  uniform float uMix, uDuree;
  varying vec3 vCouleur, vMonde;
  varying float vActive, vHauteur, vZone, vHaut;
  vec4 lire(int ligne) { return texelFetch(uEtat, ivec2(int(zone + .5), ligne), 0); }
  vec3 placer() {
    vec4 p0 = lire(0), c0 = lire(1), p1 = lire(2), c1 = lire(3);
    float k = clamp((uMix - lire(4).r) / uDuree, 0., 1.), j = k - 1.;
    float s = k * k * k * (k * (k * 6. - 15.) + 10.), r = 1. + 2.4 * j * j * j + 1.4 * j * j;
    vec3 p = mix(p0.xyz, p1.xyz, s);
    vec4 c = mix(c0, c1, s);
    vCouleur = c.rgb; vActive = c.a; vZone = zone; vHaut = haut;
    vHauteur = max(mix(p0.w, p1.w, r), .02);
    // Une commune qui change de place décolle, puis se repose.
    float vol = sin(3.14159 * s) * min(length(p1.xy - p0.xy), 60.) * .28;
    vec3 monde = vec3(p.x + position.x * p.z, haut * vHauteur + vol, p.y + position.z * p.z);
    vMonde = monde;
    return monde;
  }`;

export const RELIEF = {
  vertexShader: /* glsl */ `
    ${ETAT}
    varying vec3 vNormale;
    void main() { vNormale = normal; gl_Position = projectionMatrix * viewMatrix * vec4(placer(), 1.); }`,
  fragmentShader: /* glsl */ `
    uniform float uMaree, uMareeActive, uSurvol, uChoisie, uTemps, uChoc, uApparition;
    varying vec3 vCouleur, vMonde, vNormale;
    varying float vActive, vHauteur, vZone, vHaut;
    void main() {
      vec3 n = normalize(vNormale), vue = normalize(cameraPosition - vMonde);
      float dessus = step(.5, n.y), soleil = max(0., dot(n, normalize(vec3(-.65, .55, .5))));
      // Les murs s'allument en montant, comme une ville vue de nuit.
      float monte = pow(clamp(vHaut, 0., 1.), 1.7);
      vec3 mur = vCouleur * mix(.035, .78, monte) * (.45 + .85 * soleil);
      mur += vCouleur * .22 * pow(1. - abs(dot(n, vue)), 3.) * vHaut;
      vec3 c = mix(mur, vCouleur * (.78 + .5 * soleil), dessus);

      // Marée : ce qui dépasse du budget devient roche sombre, ce qui est recouvert reste allumé.
      float portee = 1. - smoothstep(uMaree - .02, uMaree + .02, vHauteur);
      vec3 roche = vec3(.022, .025, .062) * (.5 + 1.8 * soleil) + vec3(.05, .03, .09) * (1. - dessus) * vHaut;
      vec3 noye = mix(vec3(.02, .2, .3), vec3(.1, 1.05, .85), pow(clamp(vHauteur / max(uMaree, .1), 0., 1.), 2.2)) * mix(.18 + .5 * monte, .62 + .5 * soleil, dessus);
      c = mix(c, mix(roche, noye, portee), uMareeActive * vActive);
      float ecume = smoothstep(.34, 0., abs(vMonde.y - uMaree - .1 * sin(uTemps * 1.7 + vMonde.x * .8 + vMonde.z)));
      c += vec3(.25, 1.1, 1.) * ecume * uMareeActive * vActive * (1. - portee) * (1. - dessus);

      // Onde de choc : un anneau clair qui traverse le relief.
      float d = length(vMonde.xz), onde = exp(-pow((d - uChoc * 62.) / 3.2, 2.)) * exp(-uChoc * 1.6);
      c += vec3(1., .72, .5) * onde * .9;
      float ici = 1. - step(.5, abs(vZone - uSurvol)), elue = 1. - step(.5, abs(vZone - uChoisie));
      c = mix(c, c * 1.5 + .07, ici);
      c += elue * vec3(.32, .26, .16) * .85;
      float loin = smoothstep(120., 330., length(cameraPosition - vMonde));
      gl_FragColor = vec4(mix(c, vec3(.008, .009, .032), loin * .55) * uApparition, 1.);
      #include <colorspace_fragment>
    }`,
};

export const ARETES = {
  vertexShader: /* glsl */ `
    ${ETAT}
    void main() { vec3 p = placer(); p.y += .035; gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.); }`,
  fragmentShader: /* glsl */ `
    uniform float uMaree, uMareeActive, uSurvol, uChoisie, uApparition;
    varying vec3 vCouleur, vMonde;
    varying float vActive, vHauteur, vZone, vHaut;
    void main() {
      float elue = max(1. - step(.5, abs(vZone - uSurvol)), 1. - step(.5, abs(vZone - uChoisie)));
      float sec = uMareeActive * step(uMaree, vHauteur);
      vec3 c = mix(vec3(.05, .06, .17), vCouleur * 1.7 + .05, vActive);
      c = mix(c, vec3(.16, .13, .34), sec * vActive);
      gl_FragColor = vec4(mix(c, vec3(1.6, 1.45, 1.1), elue), mix(.5, 1., elue) * uApparition);
      #include <colorspace_fragment>
    }`,
};

/** Rendu invisible d'un pixel sous le pointeur : la couleur donne le numéro de la commune. */
export const REPERAGE = {
  vertexShader: /* glsl */ `${ETAT} void main() { gl_Position = projectionMatrix * viewMatrix * vec4(placer(), 1.); }`,
  fragmentShader: /* glsl */ `
    varying float vZone, vActive;
    void main() { float n = vActive > .5 ? floor(vZone + 1.5) : 0.; gl_FragColor = vec4(mod(n, 256.) / 255., floor(n / 256.) / 255., 0., 1.); }`,
};

/** Chaque point est une vente réelle : elle tombe à l'ouverture, puis s'envole vers le nuage de points. */
export const VENTES = {
  vertexShader: /* glsl */ `
    attribute vec3 nuage, teinte;
    attribute float graine, visible;
    uniform float uPluie, uNuage, uTemps, uPixel;
    varying vec3 vTeinte;
    varying float vAlpha;
    void main() {
      float chute = clamp((uPluie - graine * 2.6) / 1.15, 0., 1.);
      vec3 pluie = vec3(position.x, position.y + (1. - chute * chute) * (48. + graine * 34.), position.z);
      float k = clamp(uNuage * 1.6 - graine * .6, 0., 1.), s = k * k * (3. - 2. * k);
      vec3 vol = mix(position, nuage, s);
      float tour = sin(3.14159 * s);
      vol += vec3(sin(graine * 40. + s * 5.), 1.3, cos(graine * 40. + s * 5.)) * tour * 13.;
      vol.y += .22 * sin(uTemps * .9 + graine * 60.) * s;
      vec3 p = uNuage > .001 ? vol : pluie;
      float enPluie = step(.001, chute) * (1. - smoothstep(.93, 1., chute));
      vAlpha = uNuage > .001 ? smoothstep(0., .12, s) * mix(.02, .95, visible) : enPluie;
      vTeinte = teinte;
      vec4 v = viewMatrix * vec4(p, 1.);
      gl_Position = projectionMatrix * v;
      gl_PointSize = uPixel * mix(.8, 1.05, visible) * (uNuage > .001 ? 330. : 330.) / -v.z;
    }`,
  fragmentShader: /* glsl */ `
    varying vec3 vTeinte;
    varying float vAlpha;
    void main() {
      float d = length(gl_PointCoord - .5), a = smoothstep(.5, .08, d) * vAlpha;
      if (a < .01) discard;
      gl_FragColor = vec4(vTeinte * 1.15, a);
      #include <colorspace_fragment>
    }`,
};

const MONDE = /* glsl */ `varying vec3 vMonde; void main() { vec4 m = modelMatrix * vec4(position, 1.); vMonde = m.xyz; gl_Position = projectionMatrix * viewMatrix * m; }`;

export const MAREE = {
  vertexShader: MONDE,
  fragmentShader: /* glsl */ `
    uniform float uTemps, uMareeActive;
    varying vec3 vMonde;
    float alea(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
    float bruit(vec2 p) {
      vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
      return mix(mix(alea(i), alea(i + vec2(1., 0.)), f.x), mix(alea(i + vec2(0., 1.)), alea(i + 1.), f.x), f.y);
    }
    float vague(vec2 p) { return bruit(p * .11 + uTemps * .16) * 2.2 + bruit(p * .27 - uTemps * .22) + bruit(p * .6 + vec2(uTemps * .4, -uTemps * .3)) * .34; }
    void main() {
      vec2 p = vMonde.xz; float e = .5;
      float bord = 1. - smoothstep(66., 104., length(p));
      if (bord * uMareeActive < .004) discard;
      float ici = vague(p);
      vec3 n = normalize(vec3(ici - vague(p + vec2(e, 0.)), 1.25, ici - vague(p + vec2(0., e))));
      vec3 vue = normalize(cameraPosition - vMonde);
      float rasant = pow(1. - max(0., dot(n, vue)), 3.);
      float eclat = pow(max(0., dot(reflect(-normalize(vec3(.35, .42, -.8)), n), vue)), 46.);
      vec3 c = mix(vec3(.01, .16, .24), vec3(.1, .75, .75), rasant) + vec3(.55, .9, .85) * eclat;
      gl_FragColor = vec4(c, (.1 + .4 * rasant + eclat * .45) * bord * uMareeActive);
      #include <colorspace_fragment>
    }`,
};

export const SOL = {
  vertexShader: MONDE,
  fragmentShader: /* glsl */ `
    uniform float uChoc, uTemps, uApparition;
    varying vec3 vMonde;
    void main() {
      float d = length(vMonde.xz);
      vec2 g = abs(fract(vMonde.xz / 5.) - .5);
      float point = smoothstep(.055, .02, length(g - .5)) * smoothstep(210., 30., d);
      float onde = exp(-pow((d - uChoc * 62.) / 2.4, 2.)) * exp(-uChoc * 1.25);
      vec3 c = vec3(.0052, .0062, .024) + vec3(.05, .035, .16) * exp(-d * d / 6500.) * .55;
      c += vec3(.13, .12, .34) * point + vec3(1.2, .62, .36) * onde;
      gl_FragColor = vec4(c * uApparition, 1. - smoothstep(70., 215., d));
      #include <colorspace_fragment>
    }`,
};

export const CIEL = {
  vertexShader: /* glsl */ `varying vec3 vMonde; void main() { vMonde = position; gl_Position = projectionMatrix * viewMatrix * vec4(position + cameraPosition, 1.); }`,
  fragmentShader: /* glsl */ `
    uniform float uMareeActive;
    varying vec3 vMonde;
    void main() {
      vec3 d = normalize(vMonde);
      float h = d.y, lueur = exp(-pow(max(h, h * -.45) / .15, 2.)) * .75;
      vec3 chaud = mix(vec3(.12, .028, .1), vec3(.008, .085, .12), uMareeActive);
      vec3 c = vec3(.0045, .0052, .021) + chaud * lueur * (.55 + .45 * d.x) + vec3(.012, .01, .05) * smoothstep(.7, 0., h);
      gl_FragColor = vec4(c, 1.);
      #include <colorspace_fragment>
    }`,
};
