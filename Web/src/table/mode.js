// "Table" mode: the picture lies on a table and the house stands on it. This is the
// normal version. ar.html?table=0 opens the earlier one, with the house in front of
// a picture on the wall and its own targets.mind: a way out during the exhibition.
export const tableMode = new URLSearchParams(location.search).get('table') !== '0';
