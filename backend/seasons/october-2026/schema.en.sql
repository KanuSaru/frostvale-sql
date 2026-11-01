CREATE TABLE villages (id INTEGER PRIMARY KEY, name TEXT, founded INTEGER);
CREATE TABLE houses (id INTEGER PRIMARY KEY, address TEXT, village_id INTEGER REFERENCES villages(id), year_built INTEGER, haunted INTEGER);
CREATE TABLE villagers (id INTEGER PRIMARY KEY, name TEXT, species TEXT, age INTEGER, house_id INTEGER REFERENCES houses(id), turned_by INTEGER REFERENCES villagers(id), power INTEGER);
CREATE TABLE sightings (id INTEGER PRIMARY KEY, villager_id INTEGER REFERENCES villagers(id), date TEXT, place TEXT);
CREATE TABLE potions (id INTEGER PRIMARY KEY, name TEXT, potency INTEGER);
CREATE TABLE ingredients (id INTEGER PRIMARY KEY, name TEXT, rarity TEXT);
CREATE TABLE recipes (potion_id INTEGER REFERENCES potions(id), ingredient_id INTEGER REFERENCES ingredients(id), quantity INTEGER);
CREATE TABLE passages (from_house INTEGER REFERENCES houses(id), to_house INTEGER REFERENCES houses(id));
