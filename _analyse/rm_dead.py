import re
path = r'D:/PROJETS/evo-log-pro/evo-log-frontend/src/lib/api-client.ts'
lines = open(path, encoding='utf-8').read().split('\n')

dead = ['createAgency','updateAgency','deleteAgency','getCompany','listCompanyAdmins','createCompanyAdmin','createMember','updateMember','setMemberRoles','toggleMemberStatus','updatePlanning','listRolesWithPermissions','checkPermission','myAccreditations','updateAccreditation','deleteSharedAccess','createMission','demarrerMission','createCamion','getGPS','getPannes','updatePanne','debloquerCamion','associerRemorque','dissocierRemorque','getHistoriqueCouplage','getPayroll','createChartAccount','createRequisition','getRequisition','updateRequisition','deleteRequisition','submitRequisition','approveRequisition','rejectRequisition','getStock','getWorkshopRepairs','createZone','updateZone','deleteZone','createEmplacement','updateEmplacement','deleteEmplacement','createWorkshopRepair','getClient','getSupplier','createSupplier','updateSupplier','getArticle','getTier','getIncoterms','getContainerTypes','createNomenclature','getTauxBEAC','getCorridors','generateStockValuationReport','generateMouvementAnalysisReport','generateClientPerformanceReport','exportReportToCSV','exportReportToJSON','deleteMagasin','createClient','updateClient','deleteClient','getReceptions','createReceptionMag3','getDeclarationReceptionsSummary','getDeclarationReceptionsHistory','getCommandes','getTransactions','updateBande','generateWavePicking','regulariserInventaire','postDemandForecast','postStockTurnoverAnalysis','postSafetyStockCalculation','postAnomalyDetection','getForumMessages','postForumMessage','getWebRTCConfig','fetchPendingSignals','getCallStatus','getPasserellesEnAttente','getPasserelles','importBaplie','exportBaplie','assignYardSlot','calculatePortDues','generatePortInvoice','destockerPieces','getCarnetEntretien','diagnostiquerTelematics','deleteQhseRecord','createPermisTravail','checkIMDGSegregation','getBilanCSSTCNPS','getSchema','getProjet','getProgrammation','getMarche','getTitre','getConcession','getInfrastructure','getDragage','getAutorisation','getCotations','createCotation','createEpod','createAudit','updateAudit','getTicket','getNotificationPreferences','updateNotificationPreferences','getVehicle','updateVehicle','deleteVehicle','getFuelRecords','createFuelRecord','getCustomer','updateCustomer','deleteCustomer','getContracts','getAdminLogs','exportLogs','getTemplates','createTemplate','markRead','submitCotation','createWorkOrder','createBureau','getPaieProgressifs','getPaieBulletinPdfUrl','getFraisRapports']
exclude = {'getBureauxDouane', 'createReception', 'precision', 'lire'}
dead = [d for d in dead if d not in exclude]


def strip_strings(s):
    out = []
    i = 0
    n = len(s)
    q = None
    while i < n:
        c = s[i]
        if q:
            if c == chr(92):
                i += 2
                continue
            if c == q:
                q = None
            out.append(' ')
            i += 1
            continue
        if c in "'\"`":
            q = c
            out.append(' ')
            i += 1
            continue
        out.append(c)
        i += 1
    return ''.join(out)


def balance_of(s):
    t = strip_strings(s)
    return sum(t.count(c) for c in '([{') - sum(t.count(c) for c in ')]}')


spans = []
for name in dead:
    pat = re.compile(r'^\s*' + re.escape(name) + r'\s*[:=]')
    found = False
    for i, l in enumerate(lines):
        if pat.match(l):
            bal = 0
            j = i
            while j < len(lines):
                bal += balance_of(lines[j])
                st = lines[j].rstrip()
                if bal <= 0 and (st.endswith(',') or st.endswith('}') or st.endswith('};')):
                    break
                j += 1
            spans.append((i, j, name))
            found = True
            break
    if not found:
        print('NOT FOUND:', name)

spans.sort()
for k in range(1, len(spans)):
    if spans[k][0] <= spans[k - 1][1]:
        print('OVERLAP', spans[k - 1], spans[k])

removed = 0
for i, j, name in sorted(spans, reverse=True):
    del lines[i:j + 1]
    removed += j - i + 1

open(path, 'w', encoding='utf-8').write('\n'.join(lines))
print('removed members:', len(spans), 'lines:', removed)
