import { type LangObject, addTranslationsToGlobalWindowObject } from '../utils';

import deepseek from './deepseek.json';
import enDict from './dict.json';

const lang: LangObject = {
  language: 'en',
  dictionary: { ...enDict, deepseek },
};

addTranslationsToGlobalWindowObject(lang);

export default lang;
