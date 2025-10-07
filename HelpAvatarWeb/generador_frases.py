import json
import nlpaug.augmenter.word as naw
import os
import nltk
nltk.download('averaged_perceptron_tagger')
NUMERO_DE_VARIACIONES_POR_FRASE = 10000
ARCHIVO_ENTRADA = 'knowledge_base.json'
ARCHIVO_SALIDA = 'knowledge_base_aumentado.json'


def aumentar_frases(frases, n=10000):

    aug = naw.SynonymAug(aug_src='wordnet', lang='spa')
    
    frases_aumentadas = []
    
    for i, frase_original in enumerate(frases):
        print(f"Procesando frase {i+1}/{len(frases)}: \"{frase_original}\"")
        
        # Manejo del placeholder {name}
        # Lo reemplazamos temporalmente para que la librería no lo ignore o lo altere.
        contiene_placeholder = '{name}' in frase_original
        frase_para_aumentar = frase_original.replace('{name}', 'amigo')

        # Generamos 'n' variaciones de la frase
        nuevas_frases = aug.augment(frase_para_aumentar, n=n)
        
        # Si la frase original tenía el placeholder, lo volvemos a poner.
        if contiene_placeholder:
            # Nos aseguramos de que las nuevas frases también lo tengan.
            # Convertimos a lista si no lo es
            if not isinstance(nuevas_frases, list):
                nuevas_frases = [nuevas_frases]
            nuevas_frases = [f.replace('amigo', '{name}').replace('Amigo', '{name}') for f in nuevas_frases]
        
        frases_aumentadas.extend(nuevas_frases)

    # Eliminamos duplicados por si se generaron frases idénticas
    return list(set(frases_aumentadas))

def main():
    """
    Función principal que carga el JSON, procesa cada categoría y guarda el resultado.
    """
    # Verificamos si el archivo de entrada existe
    if not os.path.exists(ARCHIVO_ENTRADA):
        print(f"Error: No se encontró el archivo '{ARCHIVO_ENTRADA}'. Asegúrate de que está en la misma carpeta que el script.")
        return

    # Cargamos el archivo JSON original
    with open(ARCHIVO_ENTRADA, 'r', encoding='utf-8') as f:
        datos = json.load(f)

    # Creamos un nuevo diccionario para guardar los datos aumentados
    datos_aumentados = {}

    # Iteramos sobre cada categoría del JSON (greetings, stress_responses, etc.)
    for categoria, valores in datos.items():
        # Solo procesamos las listas de frases, ignorando otros tipos de datos
        if isinstance(valores, list) and all(isinstance(i, str) for i in valores):
            print(f"\n--- Generando frases para la categoría: {categoria} ---")
            
            # Generamos las nuevas frases
            frases_nuevas = aumentar_frases(valores, n=NUMERO_DE_VARIACIONES_POR_FRASE)
            
            # Añadimos las frases originales y las nuevas al resultado
            datos_aumentados[categoria] = valores + frases_nuevas
            
            print(f"Categoría '{categoria}' finalizada. Total de frases: {len(datos_aumentados[categoria])}")
        else:
            # Si no es una lista de frases (como 'keywords' o 'actions'), la copiamos tal cual
            print(f"\n--- Copiando categoría sin cambios: {categoria} ---")
            datos_aumentados[categoria] = valores

    # Guardamos el nuevo JSON con todas las frases generadas
    with open(ARCHIVO_SALIDA, 'w', encoding='utf-8') as f:
        json.dump(datos_aumentados, f, ensure_ascii=False, indent=2)

    print(f"\n¡Proceso completado! Se ha guardado un nuevo archivo llamado '{ARCHIVO_SALIDA}' con miles de frases nuevas.")


if __name__ == '__main__':
    main()