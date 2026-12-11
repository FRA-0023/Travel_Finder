/**
 * Travel Matrix Engine - Core Frontend Application Component (Alpine.js)
 * Decoupled & Modular Architecture
 */

        function travelApp() {
            return {
                _syncLock: false,
                lang: localStorage.getItem('tf_lang') || 'it',
                todayDate: formatLocalDate(new Date()),
                quota: { used: 230, limit: 530, remaining: 300 },
                selectedDateFilter: null,
                filterTimeSlotOutbound: 'ALL',
                filterTimeSlotReturn: 'ALL',
                filterAirport: 'ALL',
                showAdvancedFilters: false,
                showCalendar: true,
                calYear: new Date().getFullYear(),
                calMonth: new Date().getMonth(),
                calHoverDate: null,
                activeCalTarget: 'date_from',

                jumpCalTo(dateStr) {
                    if (!dateStr) return;
                    const dt = parseLocalDate(dateStr);
                    if (dt) {
                        this.calYear = dt.getFullYear();
                        this.calMonth = dt.getMonth();
                    }
                },
                query: {
                    mode: 'FLIGHT_ONLY',
                    trip_type: 'ROUND_TRIP',
                    origin: 'CRL, BRU',
                    destination: 'BGY',
                    hotel_city: '',
                    date_from: formatLocalDate(new Date()),
                    date_from_end: '',
                    date_to: (() => { const d = new Date(); d.setDate(d.getDate() + 5); return formatLocalDate(d); })(),
                    date_to_end: '',
                    flexible_dates: false,
                    nights: 1,
                    max_nights: null,
                    adults: 1,
                    rooms: 1,
                    direct_flights_only: true,
                    vpn_country: 'AUTO',
                    min_stars: '',
                    max_price_eur: '',
                    max_price_hotel_eur: '',
                    max_distance_km: '',
                    breakfast_included: false,
                    bed_type: '',
                    facilities: [],
                    order_by: 'popularity'
                },
                loading: false,
                loadingStepMessage: 'COMPUTING VECTORS...',
                loadingInterval: null,
                results: null,
                cached: false,
                errorMessage: null,
                filterCategory: 'ALL',
                sortBy: 'price_asc',

                // History state
                showHistory: false,
                loadingHistory: false,
                historyList: [],
                historyTab: 'AUTO',

                initApp() {
                    this.loadHistory();
                    this.loadQuota();
                    this.$watch('query.date_from', (val) => {
                        if (this._syncLock) return;
                        if (val && this.query.date_from_end && this.query.date_from_end < val) {
                            this.query.date_from_end = val;
                        }
                        if (val && this.query.date_to && this.query.date_to < val) {
                            this.query.date_to = val;
                        }
                        this.syncNightsFromDates();
                        if (val) {
                            const dt = parseLocalDate(val);
                            if (dt) {
                                this.calYear = dt.getFullYear();
                                this.calMonth = dt.getMonth();
                            }
                        }
                    });
                    this.$watch('query.date_to', (val) => {
                        if (this._syncLock) return;
                        if (val && this.query.date_to_end && this.query.date_to_end < val) {
                            this.query.date_to_end = val;
                        }
                        this.syncNightsFromDates();
                    });
                    // ARCHITETTURA: flusso unidirezionale date → notti. Il watcher inverso (notti → date) è stato
                    // rimosso: in Date esatte le notti sono derivate, in Finestra flessibile le notti sono un parametro
                    // indipendente e NON devono spostare la data di fine finestra.
                },

                setFlexible(on) {
                    this._syncLock = true;
                    this.query.flexible_dates = on;
                    this.activeCalTarget = 'date_from';
                    if (on) {
                        if (!this.query.date_from) {
                            this.query.date_from = this.todayDate;
                        }
                        if (!this.query.date_from_end || this.query.date_from_end <= this.query.date_from) {
                            const d = parseLocalDate(this.query.date_from);
                            d.setDate(d.getDate() + 5);
                            this.query.date_from_end = formatLocalDate(d);
                        }
                        if (!this.query.date_to || this.query.date_to <= this.query.date_from_end) {
                            const d = parseLocalDate(this.query.date_from_end);
                            d.setDate(d.getDate() + 5);
                            this.query.date_to = formatLocalDate(d);
                        }
                        if (!this.query.date_to_end || this.query.date_to_end <= this.query.date_to) {
                            const d = parseLocalDate(this.query.date_to);
                            d.setDate(d.getDate() + 5);
                            this.query.date_to_end = formatLocalDate(d);
                        }
                        if (this.query.trip_type === 'ONEWAY' && this.query.mode === 'FLIGHT_ONLY') {
                            this.query.trip_type = 'ROUND_TRIP';
                        }
                    } else {
                        this.query.date_from_end = '';
                        this.query.date_to_end = '';
                        this.query.max_nights = null;
                    }
                    this.$nextTick(() => {
                        this._syncLock = false;
                        if (!on) this.syncNightsFromDates();
                    });
                },

                get outboundDaysCount() {
                    if (!this.query.date_from) return 0;
                    if (!this.query.date_from_end || this.query.date_from_end === this.query.date_from) return 1;
                    const d1 = parseLocalDate(this.query.date_from);
                    const d2 = parseLocalDate(this.query.date_from_end);
                    if (!d1 || !d2 || d2 < d1) return 1;
                    return Math.min(15, Math.round((d2 - d1) / 86400000) + 1);
                },

                get returnDaysCount() {
                    if (!this.query.date_to) return 0;
                    if (!this.query.date_to_end || this.query.date_to_end === this.query.date_to) return 1;
                    const d1 = parseLocalDate(this.query.date_to);
                    const d2 = parseLocalDate(this.query.date_to_end);
                    if (!d1 || !d2 || d2 < d1) return 1;
                    return Math.min(15, Math.round((d2 - d1) / 86400000) + 1);
                },

                get flexCombosCount() {
                    if (!this.query.flexible_dates) return 1;
                    const n_out = this.outboundDaysCount || 1;
                    const is_rt = this.query.trip_type !== 'ONEWAY' || this.query.mode !== 'FLIGHT_ONLY';
                    if (!is_rt) return n_out;
                    const n_ret = this.returnDaysCount || 1;
                    const d1_start = parseLocalDate(this.query.date_from);
                    const d1_end = parseLocalDate(this.query.date_from_end || this.query.date_from);
                    const d2_start = parseLocalDate(this.query.date_to);
                    const d2_end = parseLocalDate(this.query.date_to_end || this.query.date_to);
                    if (!d1_start || !d2_start) return n_out * n_ret;
                    let count = 0;
                    for (let o = new Date(d1_start); o <= d1_end; o.setDate(o.getDate() + 1)) {
                        for (let r = new Date(d2_start); r <= d2_end; r.setDate(r.getDate() + 1)) {
                            if (r > o) {
                                count++;
                            }
                        }
                    }
                    return count || (n_out * n_ret);
                },

                get flexStayDurationSummary() {
                    if (!this.query.date_from || !this.query.date_to) return '—';
                    const outMin = parseLocalDate(this.query.date_from);
                    const outMax = parseLocalDate(this.query.date_from_end || this.query.date_from);
                    const retMin = parseLocalDate(this.query.date_to);
                    const retMax = parseLocalDate(this.query.date_to_end || this.query.date_to);
                    if (!outMin || !retMin) return '—';
                    const minNights = Math.max(1, Math.round((retMin.getTime() - outMax.getTime()) / 86400000));
                    const maxNights = Math.max(minNights, Math.round((retMax.getTime() - outMin.getTime()) / 86400000));
                    const it = this.lang !== 'en';
                    if (minNights === maxNights) {
                        return `${minNights} ${it ? (minNights === 1 ? 'notte' : 'notti') : (minNights === 1 ? 'night' : 'nights')}`;
                    }
                    return it ? `Da ${minNights} a ${maxNights} notti` : `${minNights} to ${maxNights} nights`;
                },

                get flexWindowDays() {
                    return this.outboundDaysCount;
                },

                get dateModeExplanation() {
                    const it = this.lang !== 'en';
                    if (!this.query.flexible_dates) {
                        return it
                            ? 'Cerco esattamente le date indicate: partenza e ritorno non vengono spostati.'
                            : 'Searches exactly the selected dates: departure and return are never shifted.';
                    }
                    const n_out = this.outboundDaysCount;
                    const n_ret = this.returnDaysCount;
                    const is_rt = this.query.trip_type !== 'ONEWAY' || this.query.mode !== 'FLIGHT_ONLY';
                    return it
                        ? (is_rt
                            ? `Abbina ogni data di andata (${n_out} giorni) a ogni data di ritorno (${n_ret} giorni). Massima efficienza API con zero date indesiderate.`
                            : `Cerca voli di andata per tutte le ${n_out} date della fascia.`)
                        : (is_rt
                            ? `Pairs each outbound date (${n_out} days) with each return date (${n_ret} days). Zero API calls wasted on unwanted dates.`
                            : `Searches outbound flights for all ${n_out} dates in the range.`);
                },

                get flexSearchEstimate() {
                    if (!this.query.flexible_dates) return null;
                    const n_out = this.outboundDaysCount || 1;
                    const is_rt = this.query.trip_type !== 'ONEWAY' || this.query.mode !== 'FLIGHT_ONLY';
                    const n_ret = is_rt ? (this.returnDaysCount || 1) : 0;
                    const flight_calls = n_out + n_ret;
                    const combos = this.flexCombosCount;
                    const it = this.lang !== 'en';
                    return {
                        calls: flight_calls,
                        label: it
                            ? `≈ ${combos} combinazioni da sole ${flight_calls} chiamate API volo (${n_out} andata + ${n_ret} ritorno). Quota residua: ${this.quota.remaining}`
                            : `≈ ${combos} combinations from only ${flight_calls} flight API calls (${n_out} outbound + ${n_ret} return). Remaining quota: ${this.quota.remaining}`
                    };
                },

                get calMonthLabel() {
                    const d = new Date(this.calYear, this.calMonth, 1);
                    const m = d.toLocaleDateString(this.lang === 'it' ? 'it-IT' : 'en-US', { month: 'long', year: 'numeric' });
                    return m.charAt(0).toUpperCase() + m.slice(1);
                },

                calPrevMonth() {
                    if (this.calMonth === 0) {
                        this.calMonth = 11;
                        this.calYear--;
                    } else {
                        this.calMonth--;
                    }
                },

                calNextMonth() {
                    if (this.calMonth === 11) {
                        this.calMonth = 0;
                        this.calYear++;
                    } else {
                        this.calMonth++;
                    }
                },

                get calStepHint() {
                    const it = this.lang !== 'en';
                    if (!this.query.flexible_dates) {
                        if (this.activeCalTarget === 'date_to' || (this.query.date_from && !this.query.date_to)) {
                            return {
                                step: 2,
                                total: 2,
                                text: it ? 'Passo 2/2: Clicca la data di ritorno sul calendario' : 'Step 2/2: Click return date on calendar',
                                target: 'date_to'
                            };
                        }
                        return {
                            step: 1,
                            total: 2,
                            text: it ? 'Passo 1/2: Clicca la data di partenza / andata' : 'Step 1/2: Click departure date on calendar',
                            target: 'date_from'
                        };
                    }

                    const is_rt = this.query.trip_type !== 'ONEWAY' || this.query.mode !== 'FLIGHT_ONLY';
                    if (!is_rt) {
                        if (this.activeCalTarget === 'date_from_end') {
                            return {
                                step: 2,
                                total: 2,
                                text: it ? 'Passo 2/2: Clicca la fine della fascia di andata' : 'Step 2/2: Click outbound window end',
                                target: 'date_from_end'
                            };
                        }
                        return {
                            step: 1,
                            total: 2,
                            text: it ? "Passo 1/2: Clicca l'inizio della fascia di andata" : 'Step 1/2: Click outbound window start',
                            target: 'date_from'
                        };
                    }

                    if (this.activeCalTarget === 'date_from') {
                        return {
                            step: 1,
                            total: 4,
                            text: it ? "Passo 1/4: Clicca l'inizio della fascia di Andata (es. 14 Dic)" : 'Step 1/4: Click outbound start date',
                            target: 'date_from'
                        };
                    }
                    if (this.activeCalTarget === 'date_from_end') {
                        return {
                            step: 2,
                            total: 4,
                            text: it ? 'Passo 2/4: Clicca la fine della fascia di Andata (es. 19 Dic)' : 'Step 2/4: Click outbound end date',
                            target: 'date_from_end'
                        };
                    }
                    if (this.activeCalTarget === 'date_to') {
                        return {
                            step: 3,
                            total: 4,
                            text: it ? "Passo 3/4: Clicca l'inizio della fascia di Ritorno (es. 28 Dic)" : 'Step 3/4: Click return start date',
                            target: 'date_to'
                        };
                    }
                    if (this.activeCalTarget === 'date_to_end') {
                        return {
                            step: 4,
                            total: 4,
                            text: it ? 'Passo 4/4: Clicca la fine della fascia di Ritorno (es. 30 Dic)' : 'Step 4/4: Click return end date',
                            target: 'date_to_end'
                        };
                    }
                    return {
                        step: 1,
                        total: 4,
                        text: it ? 'Fasce impostate. Clicca un campo o una data per modificare.' : 'Date ranges set. Click field or date to modify.',
                        target: 'date_from'
                    };
                },

                get calDays() {
                    const year = this.calYear;
                    const month = this.calMonth;
                    const firstDayIndex = (new Date(year, month, 1).getDay() + 6) % 7;
                    const totalDays = new Date(year, month + 1, 0).getDate();
                    const days = [];

                    for (let i = 0; i < firstDayIndex; i++) {
                        days.push({ dayNumber: '', dateStr: '', empty: true });
                    }

                    for (let d = 1; d <= totalDays; d++) {
                        const mm = String(month + 1).padStart(2, '0');
                        const dd = String(d).padStart(2, '0');
                        const dateStr = `${year}-${mm}-${dd}`;
                        const isPast = dateStr < this.todayDate;
                        const isToday = dateStr === this.todayDate;
                        const isStart = dateStr === this.query.date_from;
                        const isEnd = dateStr === this.query.date_to;
                        const isInRange = Boolean(
                            !this.query.flexible_dates && this.query.date_from && this.query.date_to &&
                            dateStr > this.query.date_from && dateStr < this.query.date_to
                        );
                        const isHoverRange = Boolean(
                            !this.query.flexible_dates && this.query.date_from && !this.query.date_to && this.calHoverDate &&
                            dateStr > this.query.date_from && dateStr <= this.calHoverDate
                        );

                        // ARCHITETTURA: Highlighting distinto per Doppia Fascia nel mini-calendario (Blu per Andata, Indaco per Ritorno)
                        const isOutStart = Boolean(this.query.flexible_dates && dateStr === this.query.date_from);
                        const isOutEnd = Boolean(this.query.flexible_dates && this.query.date_from_end && dateStr === this.query.date_from_end);
                        const isInOut = Boolean(
                            this.query.flexible_dates && this.query.date_from && this.query.date_from_end &&
                            dateStr >= this.query.date_from && dateStr <= this.query.date_from_end
                        );
                        const isRetStart = Boolean(this.query.flexible_dates && dateStr === this.query.date_to);
                        const isRetEnd = Boolean(this.query.flexible_dates && this.query.date_to_end && dateStr === this.query.date_to_end);
                        const isInRet = Boolean(
                            this.query.flexible_dates && this.query.date_to && this.query.date_to_end &&
                            dateStr >= this.query.date_to && dateStr <= this.query.date_to_end
                        );

                        days.push({
                            dayNumber: d,
                            dateStr,
                            empty: false,
                            isPast,
                            isToday,
                            isStart,
                            isEnd,
                            isInRange,
                            isHoverRange,
                            isOutStart,
                            isOutEnd,
                            isInOut,
                            isRetStart,
                            isRetEnd,
                            isInRet
                        });
                    }
                    return days;
                },

                selectCalDay(day) {
                    if (day.empty || day.isPast) return;
                    const dStr = day.dateStr;
                    this._syncLock = true;

                    if (!this.query.flexible_dates) {
                        // Modalità Date Fisse
                        if (this.activeCalTarget === 'date_to' || (this.query.date_from && !this.query.date_to)) {
                            if (dStr >= this.query.date_from) {
                                this.query.date_to = dStr;
                                const d1 = parseLocalDate(this.query.date_from);
                                const d2 = parseLocalDate(dStr);
                                if (d1 && d2) {
                                    this.query.nights = Math.max(1, Math.round((d2.getTime() - d1.getTime()) / 86400000));
                                }
                                if (this.query.trip_type === 'ONEWAY') {
                                    this.query.trip_type = 'ROUND_TRIP';
                                }
                                this.activeCalTarget = 'date_from';
                            } else {
                                this.query.date_from = dStr;
                                this.query.date_to = '';
                                this.activeCalTarget = 'date_to';
                            }
                        } else {
                            this.query.date_from = dStr;
                            if (this.query.trip_type !== 'ONEWAY' || this.query.mode !== 'FLIGHT_ONLY') {
                                this.query.date_to = '';
                                this.activeCalTarget = 'date_to';
                            }
                        }
                    } else {
                        // Modalità Doppia Fascia Flessibile (4 passaggi sequenziali o target puntuale)
                        const is_rt = this.query.trip_type !== 'ONEWAY' || this.query.mode !== 'FLIGHT_ONLY';
                        const target = this.activeCalTarget || 'date_from';

                        if (target === 'date_from') {
                            this.query.date_from = dStr;
                            if (!this.query.date_from_end || this.query.date_from_end < dStr) {
                                this.query.date_from_end = dStr;
                            }
                            this.activeCalTarget = 'date_from_end';
                        } else if (target === 'date_from_end') {
                            if (dStr >= this.query.date_from) {
                                this.query.date_from_end = dStr;
                                if (is_rt) {
                                    if (!this.query.date_to || this.query.date_to < dStr) {
                                        this.query.date_to = dStr;
                                    }
                                    if (!this.query.date_to_end || this.query.date_to_end < this.query.date_to) {
                                        this.query.date_to_end = this.query.date_to;
                                    }
                                    this.activeCalTarget = 'date_to';
                                } else {
                                    this.activeCalTarget = 'date_from';
                                }
                            } else {
                                this.query.date_from = dStr;
                                this.query.date_from_end = dStr;
                                this.activeCalTarget = 'date_from_end';
                            }
                        } else if (target === 'date_to') {
                            if (dStr < this.query.date_from) {
                                this.query.date_from = dStr;
                                this.query.date_from_end = dStr;
                                this.activeCalTarget = 'date_from_end';
                            } else {
                                this.query.date_to = dStr;
                                if (!this.query.date_to_end || this.query.date_to_end < dStr) {
                                    this.query.date_to_end = dStr;
                                }
                                this.activeCalTarget = 'date_to_end';
                            }
                        } else if (target === 'date_to_end') {
                            if (dStr >= (this.query.date_to || this.query.date_from)) {
                                if (!this.query.date_to) this.query.date_to = dStr;
                                this.query.date_to_end = dStr;
                                this.activeCalTarget = 'date_from';
                            } else if (dStr >= this.query.date_from) {
                                this.query.date_to = dStr;
                                this.query.date_to_end = dStr;
                                this.activeCalTarget = 'date_to_end';
                            } else {
                                this.query.date_from = dStr;
                                this.query.date_from_end = dStr;
                                this.activeCalTarget = 'date_from_end';
                            }
                        }
                    }

                    this.$nextTick(() => { this._syncLock = false; });
                },

                clearReturnDate() {
                    this._syncLock = true;
                    this.query.date_to = '';
                    this.query.trip_type = 'ONEWAY';
                    this.$nextTick(() => { this._syncLock = false; });
                },

                applyQuickDuration(nights) {
                    if (!this.query.date_from) {
                        this.query.date_from = this.todayDate;
                    }
                    const d = parseLocalDate(this.query.date_from);
                    if (d) {
                        d.setDate(d.getDate() + nights);
                        this._syncLock = true;
                        this.query.date_to = formatLocalDate(d);
                        this.query.nights = nights;
                        if (this.query.trip_type === 'ONEWAY') {
                            this.query.trip_type = 'ROUND_TRIP';
                        }
                        this.$nextTick(() => { this._syncLock = false; });
                    }
                },

                syncNightsFromDates() {
                    if (this._syncLock || this.query.flexible_dates) return;
                    if (this.query.date_from && this.query.date_to) {
                        const d1 = parseLocalDate(this.query.date_from);
                        const d2 = parseLocalDate(this.query.date_to);
                        if (d1 && d2) {
                            const diff = Math.round((d2.getTime() - d1.getTime()) / 86400000);
                            if (diff > 0) {
                                this._syncLock = true;
                                this.query.nights = diff;
                                this.$nextTick(() => { this._syncLock = false; });
                            }
                        }
                    }
                },

                syncDatesFromNights() {
                    if (this._syncLock) return;
                    if (this.query.date_from && this.query.nights > 0 && !this.query.flexible_dates) {
                        const d = parseLocalDate(this.query.date_from);
                        if (d) {
                            d.setDate(d.getDate() + parseInt(this.query.nights, 10));
                            this._syncLock = true;
                            this.query.date_to = formatLocalDate(d);
                            this.$nextTick(() => { this._syncLock = false; });
                        }
                    }
                },

                get dateTripSummary() {
                    if (!this.query.date_from) return null;
                    const it = this.lang !== 'en';
                    const fromName = this.getDayName(this.query.date_from);
                    if (!this.query.date_to) {
                        return {
                            title: (this.lang === 'en' ? 'Outbound Selected' : 'Andata Selezionata') + ` (${fromName} ${this.query.date_from})`,
                            sub: this.lang === 'en' ? 'Click return date on calendar' : 'Clicca la data di ritorno sul calendario',
                            daysCount: 1,
                            nightsCount: 0,
                            isComplete: false
                        };
                    }
                    const toName = this.getDayName(this.query.date_to);
                    if (this.query.flexible_dates) {
                        const fromName = this.getDayName(this.query.date_from);
                        const outStr = this.query.date_from_end && this.query.date_from_end !== this.query.date_from
                            ? `${this.query.date_from} ➔ ${this.query.date_from_end}`
                            : `${this.query.date_from}`;

                        const is_rt = this.query.trip_type !== 'ONEWAY' || this.query.mode !== 'FLIGHT_ONLY';
                        if (!is_rt) {
                            return {
                                title: it ? `Fascia Andata: ${this.outboundDaysCount} date` : `Outbound Range: ${this.outboundDaysCount} dates`,
                                sub: `🛫 ${fromName.slice(0,3)} ${outStr}`,
                                daysCount: this.outboundDaysCount,
                                nightsCount: 0,
                                isComplete: true
                            };
                        }

                        const retStr = this.query.date_to_end && this.query.date_to_end !== this.query.date_to
                            ? `${this.query.date_to} ➔ ${this.query.date_to_end}`
                            : (this.query.date_to || '—');

                        return {
                            title: it ? `Doppia Fascia: ${this.flexCombosCount} combinazioni` : `Dual Ranges: ${this.flexCombosCount} combinations`,
                            sub: `🛫 Andata: ${outStr} (${this.outboundDaysCount}gg) • 🛬 Ritorno: ${retStr} (${this.returnDaysCount}gg)`,
                            daysCount: this.outboundDaysCount + this.returnDaysCount,
                            nightsCount: this.query.nights,
                            isComplete: Boolean(this.query.date_to)
                        };
                    }
                    const d1 = parseLocalDate(this.query.date_from);
                    const d2 = parseLocalDate(this.query.date_to);
                    const nights = (d1 && d2) ? Math.max(1, Math.round((d2.getTime() - d1.getTime()) / 86400000)) : 1;
                    const days = nights + 1;
                    return {
                        title: `${days} ${this.lang === 'en' ? 'Days' : 'Giorni'} • ${nights} ${this.lang === 'en' ? (nights === 1 ? 'Night' : 'Nights') : (nights === 1 ? 'Notte' : 'Notti')}`,
                        sub: `${fromName} ${this.query.date_from} ➔ ${toName} ${this.query.date_to}`,
                        daysCount: days,
                        nightsCount: nights,
                        isComplete: true
                    };
                },

                setLang(l) {
                    this.lang = l;
                    localStorage.setItem('tf_lang', l);
                },

                getDayName(dateStr) {
                    if (!dateStr) return '';
                    try {
                        const dt = parseLocalDate(dateStr);
                        if (!dt) return '';
                        const day = dt.toLocaleDateString(this.lang === 'it' ? 'it-IT' : 'en-US', { weekday: 'long' });
                        return day.charAt(0).toUpperCase() + day.slice(1);
                    } catch (e) {
                        return '';
                    }
                },

                get dateFromDayName() { return this.getDayName(this.query.date_from); },
                get dateToDayName() { return this.getDayName(this.query.date_to); },

                t(k) {
                    const dict = {
                        it: {
                            subtitle: 'Motore deterministico di comparazione ed arbitraggio viaggi • 0% Commissioni OTA',
                            tripType: 'Tipo di Viaggio',
                            oneWay: 'Solo Andata',
                            roundTrip: 'Andata e Ritorno',
                            roundTripHint: 'Ritorno coordinato: seleziona data o fascia di ritorno',
                            matrixStripTitle: 'Matrice Prezzi per Data (Click per filtrare)',
                            matrixStripHotels: 'Matrice Check-In Alloggi (Prezzo Soggiorno - Click per filtrare)',
                            showAllDates: 'Mostra tutte le date',
                            depTimeLabel: 'Fascia Oraria',
                            depTimeAndata: 'Fascia Andata',
                            depTimeRitorno: 'Fascia Ritorno',
                            airportLabel: 'Aeroporto Decollo',
                            timeAll: 'Tutti',
                            timeMorning: 'Mattina (06-12)',
                            timeAfternoon: 'Pomeriggio (12-18)',
                            timeEvening: 'Sera (18-24)',
                            exportCsv: 'Esporta CSV',
                            exportCsvTitle: 'Scarica i risultati attuali in formato CSV',
                            voloAndata: 'ANDATA',
                            voloRitorno: 'RITORNO',
                            advancedOptions: 'Filtri Avanzati & Arbitraggio',
                            vpnOverrideHint: 'Default: AUTO (il motore assegna automaticamente la tariffa più conveniente. Modifica solo per forzare un Point of Sale specifico)',
                            vpnLabel: 'Mercato / VPN di Acquisto',
                            vpnHint: "Simula l'acquisto dal Point of Sale estero per estrarre tariffe residenti o sconti valuta",
                            vpnBadge: 'VPN Richiesta:',
                            activateVpn: 'Attiva VPN',
                            swapBtn: 'Inverti Tratta',
                            airbnbBtn: 'Benchmark Airbnb',
                            airbnbBenchmarkTitle: 'Confronta appartamenti su Airbnb per le stesse date e ospiti (Costo API 0)',
                            swapTitle: 'Inverti Origine e Destinazione',
                            shiftTitle: 'Suggerimento Shift Date (Arbitraggio Calendario)',
                            durationShiftTitle: 'Opportunità Durata (Arbitraggio Notti Soggiorno)',
                            applyShift: 'Filtra su questa data',
                            vpnShiftTitle: "Suggerimento Shift VPN per l'Acquisto",
                            systemActive: 'System Active • Redis AOF 24H',
                            reset: 'Reset',
                            history: 'Cronologia',
                            recentSearches: 'Ricerche Precedenti nel Database',
                            clearHistory: 'Svuota cronologia',
                            loadingHistory: 'Caricamento cronologia da Redis...',
                            noHistory: 'Nessuna ricerca precedente salvata nel database.',
                            activeMode: 'Modalità Corrente',
                            allHistory: 'Tutte',
                            showAllHistory: 'Mostra tutte le ricerche nel database',
                            noFlightHistory: 'Nessuna ricerca voli salvata nel database per questa modalità.',
                            noHotelHistory: 'Nessuna ricerca alloggi salvata nel database per questa modalità.',
                            noSmartHistory: 'Nessuna ricerca smart pairing salvata nel database per questa modalità.',
                            searchMode: 'Modalità di Ricerca',
                            flightOnly: 'Solo Voli',
                            accommodationOnly: 'Solo Alloggi',
                            smartPairing: 'Smart Pairing (Volo + Hotel)',
                            vectorsTitle: 'Vettori & Destinazioni',
                            originLabel: 'Origine',
                            originHint: 'IATA o City Hub',
                            originSub: 'Supporta aeroporti multipli separati da virgola',
                            flightDest: 'Destinazione Volo (IATA)',
                            mainDest: 'Destinazione Principale',
                            metroHint: "I codici metro come MIL o LON interrogano tutti gli scali dell'area",
                            hotelCity: 'Città Alloggio',
                            matrixTitle: 'Date & Calendario Soggiorno',
                            startDate: 'Partenza / Inizio',
                            fixedDate: 'Andata / Check-in',
                            endDate: 'Ritorno / Fine',
                            flexibleEndDate: 'Fine Finestra (Flessibile)',
                            dateFlexibleLabel: 'Attiva Date Flessibili',
                            dateFixedNote: 'Date fisse (nessuno spostamento)',
                            dateModeLabel: 'Come uso le date?',
                            dateModeFixed: 'Date esatte',
                            dateModeFlex: 'Doppia Fascia Flessibile',
                            outboundFascia: 'Fascia di Partenza (Andata)',
                            returnFascia: 'Fascia di Ritorno',
                            rangeFrom: 'Da',
                            rangeTo: 'A',
                            flexStartLabel: 'Prima partenza utile',
                            flexEndLabel: 'Ultima partenza utile',
                            calHintEnd: 'Ora clicca la data di ritorno',
                            calHintOk: 'Date confermate',
                            calHintFlexEnd: "Ora clicca l'ultimo giorno in cui potresti partire",
                            calHintFlexOk: 'Finestra di partenza impostata',
                            quickPick: 'Scelta rapida',
                            nightsShort: 'notti',
                            nightSingular: 'notte',
                            oneWayShort: 'Solo andata',
                            stayLength: 'Durata soggiorno',
                            stayLengthFixedHint: 'Calcolata da partenza e ritorno. Per cambiarla modifica le date.',
                            stayLengthFlexHint: 'Quante notti vuoi restare. Ogni valore nel range viene provato su ogni giorno di partenza.',
                            minNights: 'Notti minime',
                            maxNightsLabel: 'Notti massime',
                            pkgFlight: 'Volo',
                            pkgStay: 'Alloggio',
                            pkgOutbound: 'Andata',
                            pkgReturn: 'Ritorno',
                            pkgCheckin: 'Check-in',
                            pkgCheckout: 'Check-out',
                            pkgBreakfast: 'Colazione',
                            pkgCenter: 'dal centro',
                            optional: 'Opzionale',
                            activeWindow: 'Finestra attiva:',
                            permutedDays: 'giorni permutati',
                            specsTitle: 'Specifiche',
                            adults: 'Adulti',
                            nights: 'Notti',
                            rooms: 'Camere',
                            maxPrice: 'Max Volo (€)',
                            maxPriceHotel: 'Max Alloggio (€)',
                maxPriceBundle: 'Max Volo + Alloggio (€)',
                bundleBudgetHint: 'Budget totale pacchetto',
                            directFlights: 'Voli Diretti (Anti-Scali)',
                            antiTransits: 'Neutralizza transiti assurdi',
                            breakfastIncluded: 'Colazione Inclusa',
                            starsLabel: 'Classificazione:',
                            allStars: 'Tutte le stelle',
                            stars3: '3+ Stelle ★★★',
                            stars4: '4+ Stelle ★★★★',
                            stars5: '5 Stelle Premium ★★★★★',
                            distanceLabel: 'Distanza Centro:',
                            anyDistance: 'Qualsiasi distanza',
                            dist1km: '≤ 1 km (Centro Storico)',
                            dist3km: '≤ 3 km',
                            dist5km: '≤ 5 km',
                            dist10km: '≤ 10 km',
                            bedLabel: 'Letto:',
                            anyBed: 'Qualsiasi tipo',
                            bedDouble: 'Matrimoniale',
                            bedTwin: 'Due Letti Singoli',
                            bedSingle: 'Singolo',
                            services: 'Servizi:',
                            throttlingActive: 'Throttling attivo: 500ms tra richieste anti-429',
                            executeMatrix: 'EXECUTE MATRIX',
                            computing: 'COMPUTING VECTORS...',
                            commError: 'Errore di Comunicazione',
                            retry: 'Riprova',
                            outputTitle: 'Execution Output',
                            resultsCount: 'risultati',
                            cachedAof: '100% REDIS AOF CACHE',
                            liveFetch: 'LIVE RAPIDAPI FETCH',
                            filterLabel: 'Filtra:',
                            filterAll: 'Tutti',
                            filterPackages: 'Pacchetti',
                            filterFlights: 'Voli',
                            filterHotels: 'Alloggi',
                            sortLabel: 'Ordina:',
                            sortPriceAsc: 'Prezzo (Min → Max)',
                            sortPriceDesc: 'Prezzo (Max → Min)',
                            sortScoreDesc: 'Miglior Valutazione',
                            sortDistAsc: 'Più vicino al centro',
                            colProvider: 'Asset / Provider',
                            colDetails: 'Dettagli Tratta / Struttura',
                            colTiming: 'Timing / Soggiorno',
                            colPrice: 'Valore (EUR)',
                            colAction: 'Acquisto Diretto',
                            bestBadge: 'Absolute Best',
                            bestPkgBadge: 'Absolute Best Package',
                            voloBtn: 'VOLO',
                            hotelBtn: 'HOTEL (BOOKING)',
                            acquireBtn: 'ACQUISTA',
                            emptyTitle: 'Nessun risultato trovato per questi parametri',
                            emptyDesc: 'Prova ad allentare i filtri (es. rimuovi vincolo di distanza o colazione) oppure seleziona una data diversa.',
                            emptyReset: 'Reimposta filtri ed esegui'
                        },
                        en: {
                            subtitle: 'Deterministic travel comparison & arbitrage engine • 0% OTA Markups',
                            tripType: 'Trip Type',
                            oneWay: 'One-Way',
                            roundTrip: 'Round-Trip',
                            roundTripHint: 'Coordinated return: select return date or range',
                            matrixStripTitle: 'Matrix Price Strip by Date (Click to filter)',
                            matrixStripHotels: 'Accommodation Check-In Matrix (Stay Price - Click to filter)',
                            showAllDates: 'Show all dates',
                            depTimeLabel: 'Time Window',
                            depTimeAndata: 'Outbound Time',
                            depTimeRitorno: 'Return Time',
                            airportLabel: 'Departure Airport',
                            timeAll: 'All',
                            timeMorning: 'Morning (06-12)',
                            timeAfternoon: 'Afternoon (12-18)',
                            timeEvening: 'Evening (18-24)',
                            exportCsv: 'Export CSV',
                            exportCsvTitle: 'Download current results as CSV',
                            voloAndata: 'OUTBOUND',
                            voloRitorno: 'RETURN',
                            advancedOptions: 'Advanced Filters & Arbitrage',
                            vpnOverrideHint: 'Default: AUTO (engine automatically selects best market. Change only to force a specific Point of Sale)',
                            vpnLabel: 'Purchase Market / VPN',
                            vpnHint: 'Simulate purchase from foreign Point of Sale to extract resident tariffs or FX discounts',
                            vpnBadge: 'VPN Required:',
                            activateVpn: 'Enable VPN',
                            swapBtn: 'Swap Route',
                            airbnbBtn: 'Airbnb Benchmark',
                            airbnbBenchmarkTitle: 'Compare apartments on Airbnb for the same dates and guests (Zero API cost)',
                            swapTitle: 'Swap Origin and Destination',
                            shiftTitle: 'Date Shift Suggestion (Calendar Arbitrage)',
                            durationShiftTitle: 'Stay Duration Opportunity (Stay Length Arbitrage)',
                            applyShift: 'Filter to this date',
                            vpnShiftTitle: 'VPN Shift Suggestion for Purchase',
                            systemActive: 'System Active • Redis AOF 24H',
                            reset: 'Reset',
                            history: 'History',
                            recentSearches: 'Previous Database Searches',
                            clearHistory: 'Clear history',
                            loadingHistory: 'Loading history from Redis...',
                            noHistory: 'No previous searches found in database.',
                            activeMode: 'Current Mode',
                            allHistory: 'All',
                            showAllHistory: 'Show all searches in database',
                            noFlightHistory: 'No flight searches saved in database for this mode.',
                            noHotelHistory: 'No accommodation searches saved in database for this mode.',
                            noSmartHistory: 'No smart pairing searches saved in database for this mode.',
                            searchMode: 'Search Mode',
                            flightOnly: 'Flights Only',
                            accommodationOnly: 'Accommodations Only',
                            smartPairing: 'Smart Pairing (Flight + Hotel)',
                            vectorsTitle: 'Vectors & Destinations',
                            originLabel: 'Origin',
                            originHint: 'IATA or City Hub',
                            originSub: 'Supports multiple airports separated by commas',
                            flightDest: 'Flight Destination (IATA)',
                            mainDest: 'Main Destination',
                            metroHint: 'Metro codes like MIL or LON query all area airports',
                            hotelCity: 'Hotel City',
                            matrixTitle: 'Dates & Stay Calendar',
                            startDate: 'Departure / Start',
                            fixedDate: 'Outbound / Check-in',
                            endDate: 'Return / End',
                            flexibleEndDate: 'End Window (Flexible)',
                            dateFlexibleLabel: 'Enable Flexible Dates',
                            dateFixedNote: 'Fixed dates (no shifts)',
                            dateModeLabel: 'How should dates be used?',
                            dateModeFixed: 'Exact dates',
                            dateModeFlex: 'Dual Flexible Ranges',
                            outboundFascia: 'Departure Window (Outbound)',
                            returnFascia: 'Return Window',
                            rangeFrom: 'From',
                            rangeTo: 'To',
                            flexStartLabel: 'Earliest departure',
                            flexEndLabel: 'Latest departure',
                            calHintEnd: 'Now click the return date',
                            calHintOk: 'Dates confirmed',
                            calHintFlexEnd: 'Now click the latest day you could depart',
                            calHintFlexOk: 'Departure window set',
                            quickPick: 'Quick pick',
                            nightsShort: 'nights',
                            nightSingular: 'night',
                            oneWayShort: 'One-way',
                            stayLength: 'Stay length',
                            stayLengthFixedHint: 'Derived from departure and return. Change the dates to change it.',
                            stayLengthFlexHint: 'How many nights to stay. Each value in the range is tried on every departure day.',
                            minNights: 'Min nights',
                            maxNightsLabel: 'Max nights',
                            pkgFlight: 'Flight',
                            pkgStay: 'Stay',
                            pkgOutbound: 'Outbound',
                            pkgReturn: 'Return',
                            pkgCheckin: 'Check-in',
                            pkgCheckout: 'Check-out',
                            pkgBreakfast: 'Breakfast',
                            pkgCenter: 'from center',
                            optional: 'Optional',
                            activeWindow: 'Active window:',
                            permutedDays: 'permuted days',
                            specsTitle: 'Specifications',
                            adults: 'Adults',
                            nights: 'Nights',
                            rooms: 'Rooms',
                            maxPrice: 'Max Flight (€)',
                            maxPriceHotel: 'Max Alloggio (€)',
                maxPriceBundle: 'Max Volo + Alloggio (€)',
                bundleBudgetHint: 'Budget totale pacchetto',
                            directFlights: 'Direct Flights Only (Anti-Stopover)',
                            antiTransits: 'Eliminates absurd layovers',
                            breakfastIncluded: 'Breakfast Included',
                            starsLabel: 'Classification:',
                            allStars: 'All stars',
                            stars3: '3+ Stars ★★★',
                            stars4: '4+ Stars ★★★★',
                            stars5: '5 Stars Premium ★★★★★',
                            distanceLabel: 'Center Distance:',
                            anyDistance: 'Any distance',
                            dist1km: '≤ 1 km (City Center)',
                            dist3km: '≤ 3 km',
                            dist5km: '≤ 5 km',
                            dist10km: '≤ 10 km',
                            bedLabel: 'Bed:',
                            anyBed: 'Any type',
                            bedDouble: 'Double',
                            bedTwin: 'Twin Beds',
                            bedSingle: 'Single',
                            services: 'Amenities:',
                            throttlingActive: 'Active throttling: 500ms anti-429 pacing',
                            executeMatrix: 'EXECUTE MATRIX',
                            computing: 'COMPUTING VECTORS...',
                            commError: 'Communication Error',
                            retry: 'Retry',
                            outputTitle: 'Execution Output',
                            resultsCount: 'results',
                            cachedAof: '100% REDIS AOF CACHE',
                            liveFetch: 'LIVE RAPIDAPI FETCH',
                            filterLabel: 'Filter:',
                            filterAll: 'All',
                            filterPackages: 'Packages',
                            filterFlights: 'Flights',
                            filterHotels: 'Accommodations',
                            sortLabel: 'Sort:',
                            sortPriceAsc: 'Price (Low → High)',
                            sortPriceDesc: 'Price (High → Low)',
                            sortScoreDesc: 'Highest Rating',
                            sortDistAsc: 'Closest to Center',
                            colProvider: 'Asset / Provider',
                            colDetails: 'Route / Property Details',
                            colTiming: 'Timing / Stay',
                            colPrice: 'Price (EUR)',
                            colAction: 'Purchase (0% Markup)',
                            bestBadge: 'Absolute Best',
                            bestPkgBadge: 'Absolute Best Package',
                            voloBtn: 'FLIGHT',
                            hotelBtn: 'HOTEL (BOOKING)',
                            acquireBtn: 'ACQUISTA',
                            emptyTitle: 'No results found for these criteria',
                            emptyDesc: 'Try relaxing filters (e.g. remove distance or breakfast requirement) or select different dates.',
                            emptyReset: 'Reset filters & search'
                        }
                    };
                    const langDict = dict[this.lang] || dict['it'];
                    return langDict[k] || dict['it'][k] || k;
                },

                get matrixDaysCount() {
                    if (!this.query.date_from || !this.query.date_to) return 1;
                    const d1 = new Date(this.query.date_from + 'T00:00:00');
                    const d2 = new Date(this.query.date_to + 'T00:00:00');
                    if (isNaN(d1.getTime()) || isNaN(d2.getTime())) return 1;
                    const diff = Math.round((d2 - d1) / (1000 * 60 * 60 * 24)) + 1;
                    return diff > 0 ? Math.min(diff, 30) : 1;
                },

                get hasPackages() {
                    return (this.results || []).some(d => d.deal_type === 'package');
                },

                get hasReturnFlights() {
                    return (this.results || []).some(d => Boolean(d.return_departure_time || (d.package_details && d.package_details.return_departure_time) || (d.package_details && d.package_details.is_round_trip)));
                },

                get packageCount() {
                    return (this.results || []).filter(d => d.deal_type === 'package').length;
                },

                get flightCount() {
                    return (this.results || []).filter(d => d.deal_type === 'flight' || (d.flight_number && d.deal_type !== 'package')).length;
                },

                get hotelCount() {
                    return (this.results || []).filter(d => d.deal_type === 'accommodation' || (d.accommodation_name && d.deal_type !== 'package')).length;
                },

                get filteredResults() {
                    if (!this.results) return [];
                    let list = [...this.results];

                    // Filter by category
                    if (this.filterCategory === 'PACKAGE') {
                        list = list.filter(d => d.deal_type === 'package');
                    } else if (this.filterCategory === 'FLIGHT') {
                        list = list.filter(d => d.deal_type === 'flight' || (d.flight_number && d.deal_type !== 'package'));
                    } else if (this.filterCategory === 'ACCOMMODATION') {
                        list = list.filter(d => d.deal_type === 'accommodation' || (d.accommodation_name && d.deal_type !== 'package'));
                    }

                    // Filter by Matrix Date Strip
                    if (this.selectedDateFilter) {
                        list = list.filter(d => (d.matrix_context || d.id || '').includes(this.selectedDateFilter));
                    }

                    // Filter by Departure Time Slot (Outbound)
                    if (this.filterTimeSlotOutbound !== 'ALL') {
                        list = list.filter(d => {
                            if (!d.departure_time) return true;
                            const h = parseInt(d.departure_time.split(':')[0], 10);
                            if (isNaN(h)) return true;
                            if (this.filterTimeSlotOutbound === 'MORNING') return h >= 6 && h < 12;
                            if (this.filterTimeSlotOutbound === 'AFTERNOON') return h >= 12 && h < 18;
                            if (this.filterTimeSlotOutbound === 'EVENING') return h >= 18 || h < 6;
                            return true;
                        });
                    }

                    // Filter by Return Time Slot (Return)
                    if (this.filterTimeSlotReturn !== 'ALL') {
                        list = list.filter(d => {
                            const retTime = d.return_departure_time || (d.package_details && d.package_details.return && d.package_details.return.departure_time);
                            if (!retTime) return true;
                            const h = parseInt(retTime.split(':')[0], 10);
                            if (isNaN(h)) return true;
                            if (this.filterTimeSlotReturn === 'MORNING') return h >= 6 && h < 12;
                            if (this.filterTimeSlotReturn === 'AFTERNOON') return h >= 12 && h < 18;
                            if (this.filterTimeSlotReturn === 'EVENING') return h >= 18 || h < 6;
                            return true;
                        });
                    }

                    // Filter by Departure Airport
                    if (this.filterAirport !== 'ALL') {
                        list = list.filter(d => (d.matrix_context || '').includes(this.filterAirport + ' ->'));
                    }

                    // Sort
                    if (this.sortBy === 'price_asc') {
                        list.sort((a, b) => a.price_eur - b.price_eur);
                    } else if (this.sortBy === 'price_desc') {
                        list.sort((a, b) => b.price_eur - a.price_eur);
                    } else if (this.sortBy === 'score_desc') {
                        list.sort((a, b) => (b.review_score || 0) - (a.review_score || 0));
                    } else if (this.sortBy === 'dist_asc') {
                        list.sort((a, b) => (a.distance_to_center_km || 999) - (b.distance_to_center_km || 999));
                    }

                    return list;
                },

                toggleFacility(fid) {
                    if (!Array.isArray(this.query.facilities)) {
                        this.query.facilities = [];
                    }
                    const idx = this.query.facilities.indexOf(fid);
                    if (idx > -1) {
                        this.query.facilities.splice(idx, 1);
                    } else {
                        this.query.facilities.push(fid);
                    }
                },

                setMode(m) {
                    this.query.mode = m;
                    if (this.historyTab !== 'ALL') {
                        this.historyTab = 'AUTO';
                    }
                },

                get activeHistoryTab() {
                    return this.historyTab === 'AUTO' ? this.query.mode : this.historyTab;
                },

                get filteredHistoryList() {
                    if (!this.historyList) return [];
                    const tab = this.activeHistoryTab;
                    if (tab === 'ALL') {
                        return this.historyList;
                    }
                    return this.historyList.filter(item => item.query && item.query.mode === tab);
                },

                countHistoryFor(mode) {
                    if (!this.historyList) return 0;
                    if (mode === 'ALL') return this.historyList.length;
                    return this.historyList.filter(item => item.query && item.query.mode === mode).length;
                },

                get currentModeHistoryCount() {
                    return this.countHistoryFor(this.query.mode);
                },

                getEmptyHistoryMessage() {
                    const tab = this.activeHistoryTab;
                    if (tab === 'FLIGHT_ONLY') return this.t('noFlightHistory');
                    if (tab === 'ACCOMMODATION_ONLY') return this.t('noHotelHistory');
                    if (tab === 'COMBINED') return this.t('noSmartHistory');
                    return this.t('noHistory');
                },

                toggleHistory() {
                    this.showHistory = !this.showHistory;
                    if (this.showHistory) {
                        this.loadHistory();
                    }
                },

                async loadHistory() {
                    this.loadingHistory = true;
                    try {
                        const res = await fetch('/api/v1/history/');
                        if (res.ok) {
                            const data = await res.json();
                            this.historyList = data.history || [];
                        }
                    } catch (e) {
                        console.error('Failed to load history:', e);
                    } finally {
                        this.loadingHistory = false;
                    }
                },

                async clearHistory() {
                    try {
                        const res = await fetch('/api/v1/history/', { method: 'DELETE' });
                        if (res.ok) {
                            this.historyList = [];
                        }
                    } catch (e) {
                        console.error('Failed to clear history:', e);
                    }
                },

                applyHistoryItem(item) {
                    if (!item || !item.query) return;
                    this.query = { ...this.query, ...item.query };
                    this.query.facilities = Array.isArray(this.query.facilities) ? this.query.facilities : [];
                    if (this.historyTab !== 'ALL') {
                        this.historyTab = 'AUTO';
                    }
                    this.showHistory = false;
                    this.executeSearch(false);
                },

                formatTimestamp(ts) {
                    if (!ts) return '';
                    try {
                        const d = new Date(ts);
                        return d.toLocaleDateString(this.lang === 'it' ? 'it-IT' : 'en-US', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
                    } catch(e) {
                        return ts;
                    }
                },

                async loadQuota() {
                    try {
                        const res = await fetch('/api/v1/quota/');
                        if (res.ok) {
                            this.quota = await res.json();
                        }
                    } catch (e) {
                        console.error('Failed to load quota:', e);
                    }
                },

                get matrixPriceDays() {
                    if (!this.results || this.results.length === 0) return [];
                    const dayMap = {};
                    this.results.forEach(d => {
                        const m = (d.matrix_context || d.id || '').match(/(\d{4}-\d{2}-\d{2})/);
                        if (m) {
                            const dateStr = m[1];
                            if (!dayMap[dateStr] || d.price_eur < dayMap[dateStr].minPrice) {
                                dayMap[dateStr] = {
                                    date: dateStr,
                                    minPrice: d.price_eur
                                };
                            }
                        }
                    });
                    const days = Object.values(dayMap).sort((a, b) => a.date.localeCompare(b.date));
                    if (days.length <= 1) return [];
                    const minPriceOverall = Math.min(...days.map(d => d.minPrice));
                    return days.map(d => {
                        const dt = new Date(d.date + 'T00:00:00');
                        const dayOfWeek = dt.toLocaleDateString(this.lang === 'it' ? 'it-IT' : 'en-US', { weekday: 'short' });
                        const formattedDate = dt.toLocaleDateString(this.lang === 'it' ? 'it-IT' : 'en-US', { day: '2-digit', month: 'short' });
                        return {
                            ...d,
                            dayOfWeek,
                            formattedDate,
                            is_best: d.minPrice === minPriceOverall
                        };
                    });
                },

                get availableAirports() {
                    if (!this.results) return [];
                    const airports = new Set();
                    this.results.forEach(d => {
                        const m = (d.matrix_context || '').match(/\b([A-Z]{3})\s*->/);
                        if (m && m[1]) airports.add(m[1]);
                    });
                    return Array.from(airports).sort();
                },

                swapLocations() {
                    const o = this.query.origin;
                    const d = this.query.destination;
                    this.query.origin = d;
                    this.query.destination = o;
                    if (this.query.mode === 'COMBINED' && d && !o) {
                        this.query.hotel_city = d;
                    }
                },

                get recommendedPosText() {
                    const dest = (this.query.destination || '').replace('.AIRPORT', '').replace('.CITY', '').trim().toUpperCase();
                    const map = {
                        'JFK': '🇺🇸 USA (Tariffa residente USD)', 'EWR': '🇺🇸 USA', 'MIA': '🇺🇸 USA', 'NYC': '🇺🇸 USA', 'LAX': '🇺🇸 USA',
                        'LHR': '🇬🇧 UK (Mercato GBP)', 'LGW': '🇬🇧 UK', 'STN': '🇬🇧 UK', 'LON': '🇬🇧 UK',
                        'BCN': '🇪🇸 Spagna (Mercato Iberico)', 'MAD': '🇪🇸 Spagna', 'VLC': '🇪🇸 Spagna',
                        'WAW': '🇵🇱 Polonia (Sconto Est Europa)', 'KRK': '🇵🇱 Polonia',
                        'BER': '🇩🇪 Germania', 'FRA': '🇩🇪 Germania', 'MUC': '🇩🇪 Germania',
                        'IST': '🇹🇷 Turchia (Hub Lira/USD)', 'SAW': '🇹🇷 Turchia',
                        'BGY': '🇮🇹 Italia (Nessuna VPN)', 'MXP': '🇮🇹 Italia', 'FCO': '🇮🇹 Italia', 'MIL': '🇮🇹 Italia'
                    };
                    if (dest && map[dest]) {
                        return map[dest];
                    }
                    if (dest) {
                        return 'Auto-detect su ' + dest + ' (Nessuna VPN se UE/IT)';
                    }
                    return 'Imposta destinazione per il consiglio automatico';
                },

                get dateShiftOpportunity() {
                    if (!this.results || this.results.length === 0) return null;
                    const days = this.matrixPriceDays;
                    if (!days || days.length <= 1) return null;
                    
                    const initialDay = days.find(d => d.date === this.query.date_from) || days[0];
                    const bestDay = days.find(d => d.is_best) || days[0];
                    
                    if (bestDay.date !== initialDay.date && initialDay.minPrice > bestDay.minPrice + 1) {
                        const savings = initialDay.minPrice - bestDay.minPrice;
                        const percent = Math.round((savings / initialDay.minPrice) * 100);
                        return {
                            baseDate: initialDay.date,
                            bestDate: bestDay.date,
                            basePrice: initialDay.minPrice,
                            bestPrice: bestDay.minPrice,
                            savings: savings,
                            percent: percent,
                            formattedDate: bestDay.formattedDate + ' (' + bestDay.dayOfWeek + ')'
                        };
                    }
                    return null;
                },

                get durationShiftOpportunity() {
                    if (!this.results || this.results.length === 0) return null;
                    const dealsByNights = {};
                    this.results.forEach(d => {
                        let n = null;
                        if (d.package_details && d.package_details.nights) {
                            n = parseInt(d.package_details.nights, 10);
                        } else {
                            const m = (d.matrix_context || d.id || '').match(/\b(\d+)N\b/);
                            if (m) n = parseInt(m[1], 10);
                        }
                        if (n && n >= 1) {
                            if (!dealsByNights[n] || d.price_eur < dealsByNights[n].minPrice) {
                                dealsByNights[n] = {
                                    nights: n,
                                    minPrice: d.price_eur,
                                    deal: d
                                };
                            }
                        }
                    });

                    const durations = Object.keys(dealsByNights).map(Number).sort((a, b) => a - b);
                    if (durations.length <= 1) return null;

                    const baseNights = this.query.nights || durations[0];
                    const baseEntry = dealsByNights[baseNights];
                    if (!baseEntry) return null;

                    let bestOpportunity = null;
                    durations.forEach(n => {
                        if (n > baseNights) {
                            const entry = dealsByNights[n];
                            if (entry.minPrice < baseEntry.minPrice) {
                                const savings = baseEntry.minPrice - entry.minPrice;
                                if (!bestOpportunity || savings > bestOpportunity.savings) {
                                    bestOpportunity = {
                                        baseNights: baseNights,
                                        moreNights: n,
                                        extraNights: n - baseNights,
                                        basePrice: baseEntry.minPrice,
                                        bestPrice: entry.minPrice,
                                        savings: savings,
                                        percent: Math.round((savings / baseEntry.minPrice) * 100),
                                        deal: entry.deal
                                    };
                                }
                            }
                        }
                    });
                    return bestOpportunity;
                },

                get activeVpnSuggestion() {
                    if (!this.results || this.results.length === 0) return null;
                    const best = this.results.find(d => d.is_best) || this.results[0];
                    if (best && best.required_vpn_country && best.required_vpn_country !== 'IT') {
                        return {
                            country: best.required_vpn_country,
                            price: best.price_eur.toFixed(2)
                        };
                    }
                    return null;
                },

                cleanIata(code) {
                    if (!code) return '';
                    // Rimuove qualsiasi virgola o lista di aeroporti e restituisce il primo codice IATA di 3 caratteri
                    const m = String(code).match(/[A-Za-z]{3}/);
                    return m ? m[0].toUpperCase() : '';
                },

                getOutboundRoute(deal) {
                    if (!deal) return '';
                    const pkg = deal.package_details;
                    let orig = deal.origin || (pkg && (pkg.origin || (pkg.flight && pkg.flight.origin) || (pkg.outbound && pkg.outbound.origin))) || '';
                    let dest = deal.destination || (pkg && (pkg.destination || (pkg.flight && pkg.flight.destination) || (pkg.outbound && pkg.outbound.destination))) || '';
                    
                    let cOrig = this.cleanIata(orig);
                    let cDest = this.cleanIata(dest);

                    if (cOrig && cDest && cOrig !== cDest) return `${cOrig} ➔ ${cDest}`;

                    // Se non presente direttamente, analizza il deep_link o context
                    const text = `${deal.deep_link || ''} ${deal.matrix_context || ''} ${deal.id || ''}`;
                    const m = text.match(/\b([A-Za-z]{3})\s*(?:->|➔|_|Iata=)\s*([A-Za-z]{3})\b/i);
                    if (m && m[1].toUpperCase() !== m[2].toUpperCase()) {
                        return `${m[1].toUpperCase()} ➔ ${m[2].toUpperCase()}`;
                    }

                    if (this.query.origin && this.query.destination) {
                        cOrig = this.cleanIata(this.query.origin);
                        cDest = this.cleanIata(this.query.destination);
                        if (cOrig && cDest && cOrig !== cDest) return `${cOrig} ➔ ${cDest}`;
                    }
                    return '';
                },

                getReturnRoute(deal) {
                    if (!deal) return '';
                    const pkg = deal.package_details;
                    let rOrig = deal.return_origin || (pkg && (pkg.return_origin || (pkg.return && pkg.return.origin))) || '';
                    let rDest = deal.return_destination || (pkg && (pkg.return_destination || (pkg.return && pkg.return.destination))) || '';
                    
                    let cOrig = this.cleanIata(rOrig);
                    let cDest = this.cleanIata(rDest);
                    if (cOrig && cDest && cOrig !== cDest) return `${cOrig} ➔ ${cDest}`;

                    if (deal.trip_type === 'round_trip' || (pkg && pkg.is_round_trip)) {
                        const out = this.getOutboundRoute(deal);
                        if (out && out.includes('➔')) {
                            const parts = out.split('➔').map(s => s.trim());
                            if (parts.length === 2 && parts[0] && parts[1]) {
                                return `${parts[1]} ➔ ${parts[0]}`;
                            }
                        }
                    }
                    return '';
                },

                getVpnInfo(countryCode) {
                    if (!countryCode) return { name: '', flag: '🌐' };
                    const code = countryCode.toUpperCase();
                    const map = {
                        'BE': { name: 'Belgio', flag: '🇧🇪' },
                        'IT': { name: 'Italia', flag: '🇮🇹' },
                        'US': { name: 'USA', flag: '🇺🇸' },
                        'GB': { name: 'Regno Unito', flag: '🇬🇧' },
                        'ES': { name: 'Spagna', flag: '🇪🇸' },
                        'PL': { name: 'Polonia', flag: '🇵🇱' },
                        'DE': { name: 'Germania', flag: '🇩🇪' },
                        'FR': { name: 'Francia', flag: '🇫🇷' },
                        'TR': { name: 'Turchia', flag: '🇹🇷' },
                        'PT': { name: 'Portogallo', flag: '🇵🇹' },
                        'NL': { name: 'Paesi Bassi', flag: '🇳🇱' },
                        'AT': { name: 'Austria', flag: '🇦🇹' },
                        'CH': { name: 'Svizzera', flag: '🇨🇭' },
                        'IE': { name: 'Irlanda', flag: '🇮🇪' },
                        'GR': { name: 'Grecia', flag: '🇬🇷' },
                        'RO': { name: 'Romania', flag: '🇷🇴' }
                    };
                    return map[code] || { name: code, flag: '🌐' };
                },

                getDealVpn(deal, type = 'all') {
                    if (!deal) return null;
                    const pkg = deal.package_details;
                    if (type === 'flight') {
                        const v = (pkg && pkg.flight_vpn) || deal.required_vpn_country;
                        return v && v !== 'IT' ? v : null;
                    }
                    if (type === 'hotel') {
                        const v = (pkg && pkg.hotel_vpn) || deal.required_vpn_country;
                        return v && v !== 'IT' ? v : null;
                    }
                    const v = deal.required_vpn_country || (pkg && (pkg.vpn_country || pkg.flight_vpn || pkg.hotel_vpn));
                    return v && v !== 'IT' ? v : null;
                },

                isAirbnbDeal(deal) {
                    if (!deal) return false;
                    if (deal.deal_type === 'package') {
                        const prov = (deal.package_details && (deal.package_details.accommodation_provider || deal.package_details.hotel_provider)) || '';
                        return prov.toLowerCase().includes('airbnb');
                    }
                    return (deal.provider || '').toLowerCase().includes('airbnb');
                },

                getAccommodationProvider(deal) {
                    return this.isAirbnbDeal(deal) ? 'Airbnb' : 'Booking';
                },

                exportCSV() {
                    const list = this.filteredResults;
                    if (!list || list.length === 0) return;
                    const headers = ["ID", "Tipo", "Provider", "VPN_Mercato", "Dettagli", "Data_Contesto", "Prezzo_EUR", "Link_Acquisto", "Ritorno_Dettagli", "Ritorno_Link"];
                    const rows = list.map(d => [
                        `"${d.id || ''}"`,
                        `"${d.deal_type || ''}"`,
                        `"${d.sub_provider || d.provider || ''}"`,
                        `"${d.required_vpn_country || 'IT'}"`,
                        `"${(d.flight_number || d.accommodation_name || '').replace(/"/g, '""')}"`,
                        `"${(d.matrix_context || '').replace(/"/g, '""')}"`,
                        d.price_eur,
                        `"${d.deep_link || ''}"`,
                        `"${(d.return_flight_number || '').replace(/"/g, '""')}"`,
                        `"${d.return_deep_link || ''}"`
                    ]);
                    const csvContent = "\ufeff" + [headers.join(","), ...rows.map(e => e.join(","))].join("\n");
                    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
                    const url = URL.createObjectURL(blob);
                    const link = document.createElement("a");
                    link.setAttribute("href", url);
                    link.setAttribute("download", `travel_finder_deals_${new Date().toISOString().slice(0,10)}.csv`);
                    document.body.appendChild(link);
                    link.click();
                    document.body.removeChild(link);
                },

                resetFiltersOnly() {
                    // ARCHITETTURA: Allentamento conservativo dei filtri secondari senza cancellare rotta e date
                    this.query.min_stars = '';
                    this.query.max_price_eur = '';
                    this.query.max_price_hotel_eur = '';
                    this.query.max_distance_km = '';
                    this.query.breakfast_included = false;
                    this.query.bed_type = '';
                    this.query.facilities = [];
                    this.query.direct_flights_only = false;
                    this.filterTimeSlotOutbound = 'ALL';
                    this.filterTimeSlotReturn = 'ALL';
                    this.filterAirport = 'ALL';
                    this.selectedDateFilter = null;
                    this.errorMessage = null;
                    this.executeSearch();
                },
                resetQuery() {
                    const retD = new Date();
                    retD.setDate(retD.getDate() + 5);
                    this.query = {
                        mode: 'FLIGHT_ONLY',
                        trip_type: 'ROUND_TRIP',
                        origin: '',
                        destination: '',
                        hotel_city: '',
                        date_from: this.todayDate,
                        date_from_end: '',
                        date_to: formatLocalDate(retD),
                        date_to_end: '',
                        flexible_dates: false,
                        nights: 1,
                        max_nights: null,
                        adults: 1,
                        rooms: 1,
                        direct_flights_only: true,
                        vpn_country: 'AUTO',
                        min_stars: '',
                        max_price_eur: '',
                        max_price_hotel_eur: '',
                        max_distance_km: '',
                        breakfast_included: false,
                        bed_type: '',
                        facilities: [],
                        order_by: 'popularity'
                    };
                    this.filterTimeSlotOutbound = 'ALL';
                    this.filterTimeSlotReturn = 'ALL';
                    this.filterAirport = 'ALL';
                    this.selectedDateFilter = null;
                    this.errorMessage = null;
                },

                startLoadingSteps() {
                    const steps = this.lang === 'en' ? [
                        'ANALYZING ROUTE MATRIX...',
                        'FETCHING CARRIER VECTORS...',
                        'FILTERING BOOKING HOTELS...',
                        'CALCULATING COMBINED PAIRINGS...',
                        'OPTIMIZING LOWEST NET COST...'
                    ] : [
                        'ANALISI MATRICE ROTTE...',
                        'FETCH VETTORI UFFICIALI...',
                        'FILTRAGGIO HOTEL RAPIDAPI...',
                        'CALCOLO PAIRING COMBINATO...',
                        'VALIDAZIONE COSTO MINIMO...'
                    ];
                    let stepIdx = 0;
                    this.loadingStepMessage = steps[0];
                    this.loadingInterval = setInterval(() => {
                        stepIdx = (stepIdx + 1) % steps.length;
                        this.loadingStepMessage = steps[stepIdx];
                    }, 1200);
                },

                stopLoadingSteps() {
                    if (this.loadingInterval) {
                        clearInterval(this.loadingInterval);
                        this.loadingInterval = null;
                    }
                    this.loadingStepMessage = 'COMPUTING VECTORS...';
                },

                async executeSearch(saveHistory = true, forceLive = false) {
                    this.errorMessage = null;

                    // ARCHITETTURA: Validazione deterministica preventiva prima di consumare chiamate di rete o quota RapidAPI
                    if (this.query.mode !== 'ACCOMMODATION_ONLY') {
                        if (!this.query.origin || !this.query.origin.trim()) {
                            this.errorMessage = this.lang === 'it' 
                                ? 'Inserisci almeno un aeroporto di origine (es. CRL o BGY) prima di eseguire la ricerca.' 
                                : 'Please specify an origin airport (e.g. CRL or BGY) before searching.';
                            return;
                        }
                        if (!this.query.destination || !this.query.destination.trim()) {
                            this.errorMessage = this.lang === 'it' 
                                ? 'Inserisci la destinazione del volo (es. BGY o CRL) prima di eseguire la ricerca.' 
                                : 'Please specify a flight destination (e.g. BGY or CRL) before searching.';
                            return;
                        }
                    } else {
                        if (!this.query.hotel_city || !this.query.hotel_city.trim()) {
                            this.errorMessage = this.lang === 'it'
                                ? 'Inserisci la città di destinazione per gli alloggi (es. Bergamo, Milano).'
                                : 'Please specify destination city for accommodations (e.g. Bergamo, Milan).';
                            return;
                        }
                    }

                    this.loading = true;
                    this.startLoadingSteps();
                    
                    try {
                        const payload = {...this.query};
                        // ARCHITETTURA: Sanitizzazione difensiva del payload prima dell'invio API.
                        // Nei voli solo andata date_to e date_to_end non devono esistere per evitare espansioni incoerenti.
                        if (payload.mode === 'FLIGHT_ONLY' && payload.trip_type === 'ONEWAY') {
                            delete payload.date_to;
                            delete payload.date_to_end;
                        } else if (!payload.date_to) {
                            delete payload.date_to;
                            delete payload.date_to_end;
                        }
                        if (!payload.flexible_dates) {
                            delete payload.max_nights;
                            delete payload.date_from_end;
                            delete payload.date_to_end;
                        } else {
                            if (!payload.date_from_end) delete payload.date_from_end;
                            if (!payload.date_to_end) delete payload.date_to_end;
                            payload.nights = 1;
                            delete payload.max_nights;
                        }
                        if (!payload.hotel_city) delete payload.hotel_city;
                        if (!payload.min_stars) delete payload.min_stars;
                        if (!payload.max_price_eur) delete payload.max_price_eur;
                        if (!payload.max_price_hotel_eur) delete payload.max_price_hotel_eur;
                        if (!payload.max_distance_km) delete payload.max_distance_km;
                        else payload.max_distance_km = parseFloat(payload.max_distance_km);
                        if (!payload.bed_type) delete payload.bed_type;
                        if (!payload.facilities || payload.facilities.length === 0) delete payload.facilities;
                        
                        const shouldSave = (saveHistory === false) ? "false" : "true";
                        const isForce = (forceLive === true) ? "true" : "false";
                        const res = await fetch(`/api/v1/search/?save_history=${shouldSave}&force_live=${isForce}`, {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify(payload)
                        });
                        
                        if(res.ok) {
                            const data = await res.json();
                            
                            // Absolute Best identification
                            let minPackagePrice = Infinity;
                            let minFlightPrice = Infinity;
                            let minHotelPrice = Infinity;
                            let bestPackageId = null;
                            let bestFlightId = null;
                            let bestHotelId = null;
                            
                            (data.deals || []).forEach(d => {
                                if (d.deal_type === 'package') {
                                    if (d.price_eur < minPackagePrice) {
                                        minPackagePrice = d.price_eur;
                                        bestPackageId = d.id;
                                    }
                                } else if (d.deal_type === 'flight' || (d.provider && d.provider.includes('Flight'))) {
                                    if (d.price_eur < minFlightPrice) {
                                        minFlightPrice = d.price_eur;
                                        bestFlightId = d.id;
                                    }
                                } else {
                                    if (d.price_eur < minHotelPrice) {
                                        minHotelPrice = d.price_eur;
                                        bestHotelId = d.id;
                                    }
                                }
                            });
                            
                            this.results = (data.deals || []).map(d => ({
                                ...d,
                                is_best: d.id === bestPackageId || d.id === bestFlightId || d.id === bestHotelId
                            }));
                            
                            this.cached = data.cached;
                            
                            // Refresh history silently in background ONLY if saveHistory was requested
                            if (saveHistory) {
                                this.loadHistory();
                            }
                        } else {
                            const errText = await res.text();
                            this.errorMessage = `Server error (${res.status}): ${errText.slice(0, 120)}`;
                            this.results = [];
                        }
                    } catch (e) {
                        this.errorMessage = this.lang === 'en' ? 
                            'Connection error with search engine. Please verify server status.' : 
                            'Errore di connessione al motore di ricerca. Verifica lo stato del server.';
                        this.results = [];
                    } finally {
                        this.stopLoadingSteps();
                        this.loading = false;
                    }
                }
            }
        }
