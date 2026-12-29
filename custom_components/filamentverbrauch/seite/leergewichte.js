// Gewicht der leeren Spule einer 1-kg-Rolle in g, je Hersteller (nur Kleinbuchstaben und Ziffern).
// Aus der SpoolmanDB (https://github.com/Donkie/SpoolmanDB, MIT, Stand 29.12.2026), der dort häufigste Wert.
// Mehrere Einträge: [Gramm, Bezeichnung, …Materialien], ohne passendes Material gilt der erste.
// Dieselbe Liste steht in der App in EmptyWeights.kt.
export const SPULEN = {
  '3dfuel': [[225]], '3dhojor': [[169]], '3djake': [[240]], '3do': [[220]], '3dprintingcanada': [[230]], '3dxtech': [[340]], abaflex: [[100]],
  addnorth: [[238]], alchemakes: [[216]], amazonbasics: [[232, 'PLA'], [266, 'PLA Silk'], [252, 'ABS', 'ABS'], [390, 'PETG', 'PETG']],
  ambrosia: [[130]], ameleis: [[250]], anycubic: [[127]], artillery: [[155]], aurapol: [[250]], azurefilm: [[164]], bambulab: [[250]],
  biqu: [[250]], cc3d: [[180]], chckx: [[145]], clasohlson: [[107]], closin: [[146]], cr3d: [[231]], creality: [[120]], dasfilament: [[214]],
  deeplee: [[140]], devildesign: [[260]], elegoo: [[154]], eryone: [[187]],
  esun: [[170, 'Pappe'], [240, 'Kunststoff', 'PETG', 'ABS', 'TPU', 'HIPS']], extrudr: [[260]], fiberlogy: [[260]], fillamentum: [[230]],
  flashforge: [[170]], formfutura: [[210]], fusion: [[150]], geeetech: [[180]], gembird: [[200]], gst3d: [[200]], hatchbox: [[251]],
  hotfine: [[168]], inland: [[150]], inslogic: [[232]], jayo: [[120]], kexcelled: [[250]], kingroon: [[142]], l3d: [[210]], landu: [[189]],
  lovoon: [[200]], machi: [[150]], marswork: [[250]], nobufil: [[234]], novtau: [[145]], numakers: [[200]], overture: [[155]],
  patroneg: [[250]], polarfilament: [[190]], polymaker: [[140]], printedsolid: [[297]], printyplease: [[190]], professionallab: [[180]],
  protopasta: [[75]], prusament: [[278, 'mit NFC'], [193, 'ohne NFC']], qiditech: [[245]], r3d: [[127]], ratrig: [[219]],
  redlinefilament: [[155]], renkforce: [[126]], rosa3d: [[250]], siddament: [[200]], slic3dbyjaycar: [[130]], smartfil: [[130]],
  snapmaker: [[154]], soleyin: [[290]], spectrum: [[245]], sunlu: [[189]], tecbears: [[250]], tinmorry: [[160]], unitak3d: [[217]],
  voolt3d: [[187]], voxelpla: [[217]], ziro3d: [[250]],
};
