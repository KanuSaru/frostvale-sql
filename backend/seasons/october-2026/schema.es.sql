CREATE TABLE aldeas (id INTEGER PRIMARY KEY, nombre TEXT, fundada INTEGER);
CREATE TABLE casas (id INTEGER PRIMARY KEY, direccion TEXT, aldea_id INTEGER REFERENCES aldeas(id), anio_construccion INTEGER, embrujada INTEGER);
CREATE TABLE habitantes (id INTEGER PRIMARY KEY, nombre TEXT, especie TEXT, edad INTEGER, casa_id INTEGER REFERENCES casas(id), convertido_por INTEGER REFERENCES habitantes(id), poder INTEGER);
CREATE TABLE avistamientos (id INTEGER PRIMARY KEY, habitante_id INTEGER REFERENCES habitantes(id), fecha TEXT, lugar TEXT);
CREATE TABLE pociones (id INTEGER PRIMARY KEY, nombre TEXT, potencia INTEGER);
CREATE TABLE ingredientes (id INTEGER PRIMARY KEY, nombre TEXT, rareza TEXT);
CREATE TABLE recetas (pocion_id INTEGER REFERENCES pociones(id), ingrediente_id INTEGER REFERENCES ingredientes(id), cantidad INTEGER);
CREATE TABLE pasadizos (desde_casa INTEGER REFERENCES casas(id), hasta_casa INTEGER REFERENCES casas(id));
