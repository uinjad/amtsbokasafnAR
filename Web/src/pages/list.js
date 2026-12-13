import '../styles/main.css';
import houses from '../data/buildings.json';
import { setPageHeading } from '../i18n/index.js';

setPageHeading('listTitle');

const list = document.getElementById('house-list');

for (const house of houses) {
  const address = document.createElement('span');
  address.className = 'address';
  address.textContent = house.address;

  const years = document.createElement('span');
  years.className = 'years';
  years.textContent = house.years;

  const link = document.createElement('a');
  link.href = `house.html?id=${encodeURIComponent(house.id)}`;
  link.append(address, years);

  const item = document.createElement('li');
  item.append(link);
  list.append(item);
}
