/**
 * Self-contained glTF 2.0 Binary (.glb) Loader for Three.js r149 (UMD / global THREE).
 * Supports standard glTF 2.0 meshes, interleaved/strided bufferViews, PBR metallic-roughness,
 * KHR_materials_clearcoat/ior/specular/transmission/emissive_strength/unlit, KHR_texture_transform,
 * embedded PNG/JPEG/WebP textures (works offline & via base64 ArrayBuffer), and full node hierarchies.
 */
(function (global) {
  'use strict';

  if (!global.THREE) {
    throw new Error('THREE must be loaded before GLTFLoader.js');
  }
  const THREE = global.THREE;

  const GLB_MAGIC = 0x46546c67; // 'glTF'
  const CHUNK_JSON = 0x4e4f534a; // 'JSON'
  const CHUNK_BIN = 0x004e4942;  // 'BIN\0'

  const COMPONENT_TYPED_ARRAYS = {
    5120: Int8Array,
    5121: Uint8Array,
    5122: Int16Array,
    5123: Uint16Array,
    5125: Uint32Array,
    5126: Float32Array
  };

  const COMPONENT_SIZES = {
    5120: 1,
    5121: 1,
    5122: 2,
    5123: 2,
    5125: 4,
    5126: 4
  };

  const TYPE_SIZES = {
    SCALAR: 1,
    VEC2: 2,
    VEC3: 3,
    VEC4: 4,
    MAT2: 4,
    MAT3: 9,
    MAT4: 16
  };

  const WRAP_MODES = {
    33071: THREE.ClampToEdgeWrapping,
    33648: THREE.MirroredRepeatWrapping,
    10497: THREE.RepeatWrapping
  };

  const FILTER_MODES = {
    9728: THREE.NearestFilter,
    9729: THREE.LinearFilter,
    9984: THREE.NearestMipmapNearestFilter,
    9985: THREE.LinearMipmapNearestFilter,
    9986: THREE.NearestMipmapLinearFilter,
    9987: THREE.LinearMipmapLinearFilter
  };

  const ATTRIBUTE_MAP = {
    POSITION: 'position',
    NORMAL: 'normal',
    TANGENT: 'tangent',
    TEXCOORD_0: 'uv',
    TEXCOORD_1: 'uv2',
    COLOR_0: 'color'
  };

  function decodeUTF8(bytes) {
    if (typeof TextDecoder !== 'undefined') {
      return new TextDecoder('utf-8').decode(bytes);
    }
    let out = '';
    for (let i = 0; i < bytes.length; i++) out += String.fromCharCode(bytes[i]);
    return out;
  }

  function base64ToArrayBuffer(b64) {
    const clean = b64.indexOf(',') >= 0 ? b64.split(',')[1] : b64;
    const bin = atob(clean);
    const len = bin.length;
    const bytes = new Uint8Array(len);
    for (let i = 0; i < len; i++) bytes[i] = bin.charCodeAt(i);
    return bytes.buffer;
  }

  function decodeImageFromBlob(bytes, mimeType) {
    return new Promise(function (resolve, reject) {
      const mime = mimeType || 'image/png';
      const blob = new Blob([bytes], { type: mime });
      const url = URL.createObjectURL(blob);
      const img = new Image();
      img.onload = function () {
        URL.revokeObjectURL(url);
        resolve(img);
      };
      img.onerror = function (err) {
        URL.revokeObjectURL(url);
        // Fallback to data URI in restricted contexts
        let binary = '';
        const chunk = 0x8000;
        for (let i = 0; i < bytes.length; i += chunk) {
          binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
        }
        const img2 = new Image();
        img2.onload = function () { resolve(img2); };
        img2.onerror = function () { reject(err || new Error('Failed to decode GLB image')); };
        img2.src = 'data:' + mime + ';base64,' + btoa(binary);
      };
      img.src = url;
    });
  }

  class GLTFLoader {
    constructor(manager) {
      this.manager = manager || THREE.DefaultLoadingManager;
    }

    load(url, onLoad, onProgress, onError) {
      const self = this;
      if (typeof url === 'string' && url.indexOf('data:') === 0) {
        try {
          const buf = base64ToArrayBuffer(url);
          self.parse(buf, '', onLoad, onError);
        } catch (err) {
          if (onError) onError(err);
        }
        return;
      }

      fetch(url)
        .then(function (res) {
          if (!res.ok) throw new Error('HTTP ' + res.status + ' loading ' + url);
          return res.arrayBuffer();
        })
        .then(function (buf) {
          self.parse(buf, '', onLoad, onError);
        })
        .catch(function (err) {
          if (onError) onError(err);
          else console.error('[GLTFLoader]', err);
        });
    }

    parseBase64(b64, onLoad, onError) {
      try {
        const buf = base64ToArrayBuffer(b64);
        this.parse(buf, '', onLoad, onError);
      } catch (err) {
        if (onError) onError(err);
      }
    }

    parse(data, path, onLoad, onError) {
      try {
        const buffer = data instanceof ArrayBuffer ? data : data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength);
        const view = new DataView(buffer);
        if (buffer.byteLength < 12) throw new Error('GLB buffer too small');

        const magic = view.getUint32(0, true);
        if (magic !== GLB_MAGIC) throw new Error('Not a valid GLB file (bad magic)');

        const version = view.getUint32(4, true);
        if (version !== 2) throw new Error('Unsupported glTF version: ' + version);

        const totalLength = view.getUint32(8, true);
        let offset = 12;
        let json = null;
        let binChunk = null;

        while (offset + 8 <= totalLength && offset + 8 <= buffer.byteLength) {
          const chunkLen = view.getUint32(offset, true);
          const chunkType = view.getUint32(offset + 4, true);
          offset += 8;
          if (chunkType === CHUNK_JSON) {
            const jsonBytes = new Uint8Array(buffer, offset, chunkLen);
            json = JSON.parse(decodeUTF8(jsonBytes));
          } else if (chunkType === CHUNK_BIN) {
            binChunk = buffer.slice(offset, offset + chunkLen);
          }
          offset += chunkLen;
        }

        if (!json) throw new Error('GLB missing JSON chunk');
        this._buildGLTF(json, binChunk).then(
          function (result) { if (onLoad) onLoad(result); },
          function (err) { if (onError) onError(err); else console.error('[GLTFLoader]', err); }
        );
      } catch (err) {
        if (onError) onError(err);
        else console.error('[GLTFLoader]', err);
      }
    }

    async _buildGLTF(json, binChunk) {
      const buffers = [];
      const bufDefs = json.buffers || [];
      for (let i = 0; i < bufDefs.length; i++) {
        const bd = bufDefs[i];
        if (!bd.uri && i === 0 && binChunk) {
          buffers.push(binChunk);
        } else if (bd.uri && bd.uri.indexOf('data:') === 0) {
          buffers.push(base64ToArrayBuffer(bd.uri));
        } else {
          buffers.push(new ArrayBuffer(bd.byteLength || 0));
        }
      }

      const bufferViews = (json.bufferViews || []).map(function (bv) {
        const buf = buffers[bv.buffer || 0];
        return {
          buffer: buf,
          byteOffset: bv.byteOffset || 0,
          byteLength: bv.byteLength || 0,
          byteStride: bv.byteStride || 0
        };
      });

      const accessorCache = {};
      function getAccessor(index) {
        if (accessorCache[index]) return accessorCache[index];
        const acc = json.accessors[index];
        const itemSize = TYPE_SIZES[acc.type];
        const TypedArray = COMPONENT_TYPED_ARRAYS[acc.componentType];
        const compBytes = COMPONENT_SIZES[acc.componentType];
        const count = acc.count;
        const normalized = !!acc.normalized;

        let attr;
        if (acc.bufferView === undefined) {
          attr = new THREE.BufferAttribute(new TypedArray(count * itemSize), itemSize, normalized);
        } else {
          const bv = bufferViews[acc.bufferView];
          const byteOffset = bv.byteOffset + (acc.byteOffset || 0);
          const elemBytes = compBytes * itemSize;

          if (bv.byteStride && bv.byteStride !== elemBytes) {
            const stride = bv.byteStride;
            const out = new TypedArray(count * itemSize);
            const srcView = new DataView(bv.buffer);
            for (let i = 0; i < count; i++) {
              const base = byteOffset + i * stride;
              for (let k = 0; k < itemSize; k++) {
                const off = base + k * compBytes;
                let val = 0;
                switch (acc.componentType) {
                  case 5120: val = srcView.getInt8(off); break;
                  case 5121: val = srcView.getUint8(off); break;
                  case 5122: val = srcView.getInt16(off, true); break;
                  case 5123: val = srcView.getUint16(off, true); break;
                  case 5125: val = srcView.getUint32(off, true); break;
                  case 5126: val = srcView.getFloat32(off, true); break;
                }
                out[i * itemSize + k] = val;
              }
            }
            attr = new THREE.BufferAttribute(out, itemSize, normalized);
          } else {
            const byteLen = count * itemSize * compBytes;
            let typed;
            if (byteOffset % compBytes === 0) {
              typed = new TypedArray(bv.buffer, byteOffset, count * itemSize);
            } else {
              const copy = bv.buffer.slice(byteOffset, byteOffset + byteLen);
              typed = new TypedArray(copy);
            }
            attr = new THREE.BufferAttribute(typed, itemSize, normalized);
          }
        }

        // Handle sparse accessor overrides if present
        if (acc.sparse) {
          const sp = acc.sparse;
          const spCount = sp.count;
          const idxBv = bufferViews[sp.indices.bufferView];
          const idxOff = idxBv.byteOffset + (sp.indices.byteOffset || 0);
          const IdxTA = COMPONENT_TYPED_ARRAYS[sp.indices.componentType];
          const idxArr = new IdxTA(idxBv.buffer.slice(idxOff, idxOff + spCount * COMPONENT_SIZES[sp.indices.componentType]));

          const valBv = bufferViews[sp.values.bufferView];
          const valOff = valBv.byteOffset + (sp.values.byteOffset || 0);
          const valArr = new TypedArray(valBv.buffer.slice(valOff, valOff + spCount * itemSize * compBytes));

          const cloned = new TypedArray(attr.array);
          for (let i = 0; i < spCount; i++) {
            const targetIdx = idxArr[i];
            for (let k = 0; k < itemSize; k++) {
              cloned[targetIdx * itemSize + k] = valArr[i * itemSize + k];
            }
          }
          attr = new THREE.BufferAttribute(cloned, itemSize, normalized);
        }

        accessorCache[index] = attr;
        return attr;
      }

      // Decode all embedded images in parallel
      const images = await Promise.all(
        (json.images || []).map(function (imgDef) {
          if (imgDef.bufferView !== undefined) {
            const bv = bufferViews[imgDef.bufferView];
            const bytes = new Uint8Array(bv.buffer, bv.byteOffset, bv.byteLength);
            return decodeImageFromBlob(bytes, imgDef.mimeType || 'image/png');
          }
          if (imgDef.uri && imgDef.uri.indexOf('data:') === 0) {
            return new Promise(function (resolve, reject) {
              const img = new Image();
              img.onload = function () { resolve(img); };
              img.onerror = reject;
              img.src = imgDef.uri;
            });
          }
          return Promise.resolve(null);
        })
      );

      const textureCache = {};
      function getTexture(texInfo, isSRGB) {
        if (!texInfo || texInfo.index === undefined) return null;
        const texDef = (json.textures || [])[texInfo.index];
        if (!texDef) return null;
        const img = images[texDef.source];
        if (!img) return null;

        const transform = texInfo.extensions && texInfo.extensions.KHR_texture_transform;
        const key = texInfo.index + '_' + (isSRGB ? 'srgb' : 'lin') + (transform ? '_' + JSON.stringify(transform) : '');
        if (textureCache[key]) return textureCache[key];

        const tex = new THREE.Texture(img);
        tex.flipY = false;
        tex.encoding = isSRGB ? THREE.sRGBEncoding : THREE.LinearEncoding;

        const sampler = texDef.sampler !== undefined ? (json.samplers || [])[texDef.sampler] : null;
        if (sampler) {
          tex.wrapS = WRAP_MODES[sampler.wrapS] || THREE.RepeatWrapping;
          tex.wrapT = WRAP_MODES[sampler.wrapT] || THREE.RepeatWrapping;
          if (sampler.magFilter && FILTER_MODES[sampler.magFilter]) tex.magFilter = FILTER_MODES[sampler.magFilter];
          if (sampler.minFilter && FILTER_MODES[sampler.minFilter]) tex.minFilter = FILTER_MODES[sampler.minFilter];
        } else {
          tex.wrapS = THREE.RepeatWrapping;
          tex.wrapT = THREE.RepeatWrapping;
        }

        if (transform) {
          if (transform.offset) tex.offset.set(transform.offset[0], transform.offset[1]);
          if (transform.rotation !== undefined) tex.rotation = transform.rotation;
          if (transform.scale) tex.repeat.set(transform.scale[0], transform.scale[1]);
        }

        tex.needsUpdate = true;
        textureCache[key] = tex;
        return tex;
      }

      // Build materials
      const materials = (json.materials || []).map(function (matDef) {
        const ext = matDef.extensions || {};
        const pbr = matDef.pbrMetallicRoughness || {};

        if (ext.KHR_materials_unlit) {
          const mat = new THREE.MeshBasicMaterial();
          mat.name = matDef.name || '';
          if (pbr.baseColorFactor) {
            mat.color.setRGB(pbr.baseColorFactor[0], pbr.baseColorFactor[1], pbr.baseColorFactor[2]);
            if (pbr.baseColorFactor[3] < 1) mat.opacity = pbr.baseColorFactor[3];
          }
          if (pbr.baseColorTexture) mat.map = getTexture(pbr.baseColorTexture, true);
          if (matDef.doubleSided) mat.side = THREE.DoubleSide;
          if (matDef.alphaMode === 'BLEND') { mat.transparent = true; mat.depthWrite = false; }
          else if (matDef.alphaMode === 'MASK') { mat.alphaTest = matDef.alphaCutoff !== undefined ? matDef.alphaCutoff : 0.5; }
          return mat;
        }

        const needsPhysical = !!(
          ext.KHR_materials_clearcoat ||
          ext.KHR_materials_transmission ||
          ext.KHR_materials_ior ||
          ext.KHR_materials_specular ||
          ext.KHR_materials_sheen
        );

        const mat = needsPhysical ? new THREE.MeshPhysicalMaterial() : new THREE.MeshStandardMaterial();
        mat.name = matDef.name || '';

        const bcf = pbr.baseColorFactor || [1, 1, 1, 1];
        mat.color.setRGB(bcf[0], bcf[1], bcf[2]);
        mat.opacity = bcf[3] !== undefined ? bcf[3] : 1.0;

        mat.metalness = pbr.metallicFactor !== undefined ? pbr.metallicFactor : 1.0;
        mat.roughness = pbr.roughnessFactor !== undefined ? pbr.roughnessFactor : 1.0;

        if (pbr.baseColorTexture) {
          mat.map = getTexture(pbr.baseColorTexture, true);
        }
        if (pbr.metallicRoughnessTexture) {
          const mrTex = getTexture(pbr.metallicRoughnessTexture, false);
          mat.metalnessMap = mrTex;
          mat.roughnessMap = mrTex;
        }
        if (matDef.normalTexture) {
          mat.normalMap = getTexture(matDef.normalTexture, false);
          const sc = matDef.normalTexture.scale !== undefined ? matDef.normalTexture.scale : 1.0;
          mat.normalScale = new THREE.Vector2(sc, sc);
        }
        if (matDef.occlusionTexture) {
          mat.aoMap = getTexture(matDef.occlusionTexture, false);
          mat.aoMapIntensity = matDef.occlusionTexture.strength !== undefined ? matDef.occlusionTexture.strength : 1.0;
        }
        if (matDef.emissiveFactor) {
          mat.emissive.setRGB(matDef.emissiveFactor[0], matDef.emissiveFactor[1], matDef.emissiveFactor[2]);
        }
        if (matDef.emissiveTexture) {
          mat.emissiveMap = getTexture(matDef.emissiveTexture, true);
          if (!matDef.emissiveFactor) mat.emissive.setRGB(1, 1, 1);
        }
        if (ext.KHR_materials_emissive_strength && ext.KHR_materials_emissive_strength.emissiveStrength !== undefined) {
          mat.emissiveIntensity = ext.KHR_materials_emissive_strength.emissiveStrength;
        }

        if (needsPhysical) {
          if (ext.KHR_materials_clearcoat) {
            const cc = ext.KHR_materials_clearcoat;
            mat.clearcoat = cc.clearcoatFactor !== undefined ? cc.clearcoatFactor : 0;
            mat.clearcoatRoughness = cc.clearcoatRoughnessFactor !== undefined ? cc.clearcoatRoughnessFactor : 0;
            if (cc.clearcoatTexture) mat.clearcoatMap = getTexture(cc.clearcoatTexture, false);
            if (cc.clearcoatRoughnessTexture) mat.clearcoatRoughnessMap = getTexture(cc.clearcoatRoughnessTexture, false);
            if (cc.clearcoatNormalTexture) mat.clearcoatNormalMap = getTexture(cc.clearcoatNormalTexture, false);
          }
          if (ext.KHR_materials_ior && ext.KHR_materials_ior.ior !== undefined) {
            mat.ior = ext.KHR_materials_ior.ior;
          }
          if (ext.KHR_materials_transmission) {
            const tr = ext.KHR_materials_transmission;
            mat.transmission = tr.transmissionFactor !== undefined ? tr.transmissionFactor : 0;
            if (tr.transmissionTexture) mat.transmissionMap = getTexture(tr.transmissionTexture, false);
          }
          if (ext.KHR_materials_specular) {
            const sp = ext.KHR_materials_specular;
            if (sp.specularFactor !== undefined) mat.specularIntensity = sp.specularFactor;
            if (sp.specularColorFactor) {
              mat.specularColor = new THREE.Color().setRGB(
                sp.specularColorFactor[0], sp.specularColorFactor[1], sp.specularColorFactor[2]
              );
            }
          }
        }

        if (matDef.doubleSided) mat.side = THREE.DoubleSide;
        if (matDef.alphaMode === 'BLEND') {
          mat.transparent = true;
          mat.depthWrite = false;
        } else if (matDef.alphaMode === 'MASK') {
          mat.alphaTest = matDef.alphaCutoff !== undefined ? matDef.alphaCutoff : 0.5;
        } else {
          mat.transparent = false;
        }

        return mat;
      });

      const defaultMat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.7, metalness: 0.0 });

      // Build meshes
      function buildMesh(meshIndex) {
        const meshDef = json.meshes[meshIndex];
        const prims = meshDef.primitives || [];
        const created = [];

        for (let p = 0; p < prims.length; p++) {
          const prim = prims[p];
          const geom = new THREE.BufferGeometry();
          const attrs = prim.attributes || {};

          for (const key in attrs) {
            if (!Object.prototype.hasOwnProperty.call(attrs, key)) continue;
            const targetName = ATTRIBUTE_MAP[key];
            if (!targetName) continue;
            geom.setAttribute(targetName, getAccessor(attrs[key]));
          }

          if (prim.indices !== undefined) {
            let idxAttr = getAccessor(prim.indices);
            if (idxAttr.array instanceof Uint8Array) {
              idxAttr = new THREE.BufferAttribute(new Uint16Array(idxAttr.array), 1);
            }
            geom.setIndex(idxAttr);
          }

          if (!geom.attributes.normal) {
            geom.computeVertexNormals();
          }
          if (geom.attributes.uv && !geom.attributes.uv2) {
            geom.setAttribute('uv2', geom.attributes.uv);
          }

          let mat = prim.material !== undefined ? materials[prim.material] : defaultMat;
          if (geom.attributes.color && !mat.vertexColors) {
            mat = mat.clone();
            mat.vertexColors = true;
          }

          const mode = prim.mode !== undefined ? prim.mode : 4;
          let obj;
          if (mode === 0) {
            obj = new THREE.Points(geom, new THREE.PointsMaterial({ color: 0xffffff, size: 0.05 }));
          } else if (mode === 1) {
            obj = new THREE.LineSegments(geom, new THREE.LineBasicMaterial({ color: 0xffffff }));
          } else if (mode === 3) {
            obj = new THREE.Line(geom, new THREE.LineBasicMaterial({ color: 0xffffff }));
          } else {
            obj = new THREE.Mesh(geom, mat);
          }
          obj.name = prims.length > 1 ? (meshDef.name || 'Mesh') + '_' + p : (meshDef.name || '');
          created.push(obj);
        }

        if (created.length === 1) return created[0];
        const grp = new THREE.Group();
        grp.name = meshDef.name || '';
        for (let i = 0; i < created.length; i++) grp.add(created[i]);
        return grp;
      }

      // Build nodes
      const nodeDefs = json.nodes || [];
      function buildNode(nodeIndex) {
        const nd = nodeDefs[nodeIndex];
        let obj;
        if (nd.mesh !== undefined) {
          const meshObj = buildMesh(nd.mesh);
          if (nd.children && nd.children.length > 0 && !(meshObj instanceof THREE.Group)) {
            obj = new THREE.Group();
            obj.add(meshObj);
          } else {
            obj = meshObj;
          }
        } else {
          obj = new THREE.Group();
        }
        if (nd.name) obj.name = nd.name;

        if (nd.matrix) {
          const m = new THREE.Matrix4().fromArray(nd.matrix);
          m.decompose(obj.position, obj.quaternion, obj.scale);
        } else {
          if (nd.translation) obj.position.fromArray(nd.translation);
          if (nd.rotation) obj.quaternion.fromArray(nd.rotation);
          if (nd.scale) obj.scale.fromArray(nd.scale);
        }

        if (nd.children) {
          for (let c = 0; c < nd.children.length; c++) {
            obj.add(buildNode(nd.children[c]));
          }
        }
        return obj;
      }

      // Build scenes
      const scenes = (json.scenes || [{ nodes: [] }]).map(function (scDef) {
        const sc = new THREE.Group();
        sc.name = scDef.name || 'Scene';
        const roots = scDef.nodes || [];
        for (let r = 0; r < roots.length; r++) {
          sc.add(buildNode(roots[r]));
        }
        return sc;
      });

      const sceneIndex = json.scene !== undefined ? json.scene : 0;
      return {
        scene: scenes[sceneIndex] || new THREE.Group(),
        scenes: scenes,
        asset: json.asset || {},
        parser: { json: json }
      };
    }
  }

  THREE.GLTFLoader = GLTFLoader;
})(typeof window !== 'undefined' ? window : globalThis);
