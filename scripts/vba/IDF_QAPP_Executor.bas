Attribute VB_Name = "IDF_QAPP_Executor"
Option Explicit

' =====================================================================================================
' IDF QAPP - Executor do comando de gravacao das planilhas oficiais F0803002 (Fechamento IDF nacional)
'
' O QAPP (Nacionais > Fechamento IDF > Pre-fechamento IDF) valida o mes e gera o comando CSV com uma linha
' por celula: Ano;Mes;Versao;Fornecedor;Planilha;Caminho;Aba;Celula;Campo;Valor;Verificacao
'
' IDF_QAPP_Simular : abre as planilhas SOMENTE LEITURA, confere aba, celula e cabecalho do mes
'                    (coluna Verificacao, ex.: IQ!K3=Set) e gera o manifesto com Status SIMULADO.
'                    Nada e gravado. Use sempre antes de aplicar.
' IDF_QAPP_Aplicar : 1) copia TODAS as planilhas do comando para IDF_SQE_HISTORICO (se a copia falhar,
'                    nada e gravado); 2) confere cada planilha inteira antes de gravar; 3) grava somente as
'                    celulas do comando; 4) salva; 5) reabre somente leitura e rele cada celula;
'                    6) gera o manifesto (Status OK / DIVERGENTE / ERRO).
' IDF_QAPP_Testar_Em_Copia : copia as planilhas do comando para uma pasta de teste escolhida e aplica LA
'                    (mesmas conferencias, gravacao e releitura). As planilhas oficiais NAO sao alteradas.
'                    O manifesto traz o caminho da copia: o QAPP recusa esse manifesto para publicacao.
'
' Depois da aplicacao, envie o manifesto em QAPP > Pre-fechamento IDF > Registrar manifesto. O QAPP so marca
' o mes como PUBLICADO se todas as celulas voltarem OK e iguais ao comando.
' Cabecalho do mes diferente do esperado, aba ausente, celula com formula ou arquivo em uso: as linhas da
' planilha ficam ERRO e nada e gravado naquela planilha.
' =====================================================================================================

Private Const PASTA_HIST As String = "Z:\D-NACIONAIS\Planilha de fechamento do IDF\IDF_SQE_HISTORICO\"
Private Const COLUNAS As String = "Ano;Mes;Versao;Fornecedor;Planilha;Caminho;Aba;Celula;Campo;Valor;Verificacao"
Private Const MANIFESTO As String = "Ano;Mes;Versao;Fornecedor;Planilha;Caminho;Aba;Celula;Valor_anterior;Valor_novo;Valor_relido;Status;Mensagem"

Private Const MODO_SIMULAR As Long = 0
Private Const MODO_APLICAR As Long = 1
Private Const MODO_COPIA As Long = 2

' Colunas do comando (base 0)
Private Const C_ANO As Long = 0
Private Const C_MES As Long = 1
Private Const C_VERSAO As Long = 2
Private Const C_FORN As Long = 3
Private Const C_PLAN As Long = 4
Private Const C_CAMINHO As Long = 5
Private Const C_ABA As Long = 6
Private Const C_CEL As Long = 7
Private Const C_VALOR As Long = 9
Private Const C_VERIF As Long = 10
Private Const N_COLUNAS As Long = 11

' Colunas do resultado
Private Const R_ANTERIOR As Long = 0
Private Const R_RELIDO As Long = 1
Private Const R_STATUS As Long = 2
Private Const R_MSG As Long = 3

Public Sub IDF_QAPP_Simular()
    Executar MODO_SIMULAR
End Sub

Public Sub IDF_QAPP_Aplicar()
    Executar MODO_APLICAR
End Sub

Public Sub IDF_QAPP_Testar_Em_Copia()
    Executar MODO_COPIA
End Sub

Private Sub Executar(ByVal modo As Long)
    Dim arquivo As Variant, cmd() As String, res() As String, n As Long, i As Long
    Dim porArquivo As Object, caminho As Variant, idx As Variant
    Dim fso As Object, wb As Workbook, ws As Worksheet
    Dim gravou As Boolean, erroArquivo As String, falhaConf As String
    Dim manifestoPath As String, txtResumo As String, msgFalha As String
    Dim calcAnterior As Long, aplicar As Boolean, efetivo As Object, pastaTeste As String

    aplicar = (modo <> MODO_SIMULAR)

    arquivo = Application.GetOpenFilename("Comando IDF QAPP (*.csv),*.csv", , "Selecione o comando IDF QAPP")
    If VarType(arquivo) = vbBoolean Then Exit Sub

    On Error GoTo Falha
    n = LerComando(CStr(arquivo), cmd)
    ReDim res(1 To n, 0 To 3)

    Set fso = CreateObject("Scripting.FileSystemObject")
    Set porArquivo = CreateObject("Scripting.Dictionary")
    For i = 1 To n
        If Not porArquivo.Exists(cmd(i, C_CAMINHO)) Then porArquivo.Add cmd(i, C_CAMINHO), New Collection
        porArquivo(cmd(i, C_CAMINHO)).Add i
    Next i

    For Each caminho In porArquivo.Keys
        If Not fso.FileExists(caminho) Then Err.Raise vbObjectError + 11, , "Planilha nao encontrada: " & caminho
    Next caminho

    Set efetivo = CreateObject("Scripting.Dictionary")
    For Each caminho In porArquivo.Keys
        efetivo.Add caminho, CStr(caminho)
    Next caminho

    If modo = MODO_COPIA Then
        With Application.FileDialog(msoFileDialogFolderPicker)
            .Title = "Pasta de TESTE para as copias (nao use a pasta oficial)"
            If .Show <> -1 Then Exit Sub
            pastaTeste = .SelectedItems(1)
        End With
        If Right(pastaTeste, 1) <> "\" Then pastaTeste = pastaTeste & "\"
        pastaTeste = pastaTeste & "IDF_QAPP_TESTE_" & Format(Now, "yyyymmdd_hhnnss") & "\"
        CriarPastas fso, pastaTeste
        For Each caminho In porArquivo.Keys
            If StrComp(fso.GetParentFolderName(caminho) & "\", pastaTeste, vbTextCompare) = 0 Then Err.Raise vbObjectError + 30, , "Pasta de teste igual a pasta oficial."
            fso.CopyFile CStr(caminho), pastaTeste & fso.GetFileName(caminho), True
            efetivo(caminho) = pastaTeste & fso.GetFileName(caminho)
        Next caminho
        MsgBox "TESTE EM COPIA" & vbCrLf & vbCrLf & porArquivo.Count & " planilha(s) copiada(s) para:" & vbCrLf & pastaTeste & vbCrLf & vbCrLf & _
               "As planilhas oficiais NAO serao alteradas.", vbInformation, "IDF QAPP - Teste em copia"
    End If

    If modo = MODO_APLICAR Then
        If MsgBox("Gravar " & n & " celula(s) em " & porArquivo.Count & " planilha(s) oficial(is)?" & vbCrLf & vbCrLf & _
                  "Referencia: " & cmd(1, C_MES) & "/" & cmd(1, C_ANO) & " - versao " & cmd(1, C_VERSAO) & vbCrLf & _
                  "Antes da gravacao sera feito um snapshot de todas as planilhas.", _
                  vbYesNo + vbExclamation, "IDF QAPP - Aplicar") <> vbYes Then Exit Sub
        CriarSnapshot fso, CStr(arquivo), porArquivo, cmd(1, C_ANO), cmd(1, C_MES), cmd(1, C_VERSAO)
    End If

    calcAnterior = Application.Calculation
    Application.ScreenUpdating = False
    Application.DisplayAlerts = False
    Application.AskToUpdateLinks = False
    Application.EnableEvents = False

    For Each caminho In porArquivo.Keys
        erroArquivo = ""
        gravou = False
        Set wb = Nothing
        On Error Resume Next
        Set wb = Workbooks.Open(Filename:=CStr(efetivo(caminho)), UpdateLinks:=0, ReadOnly:=Not aplicar)
        If wb Is Nothing Then erroArquivo = "Nao foi possivel abrir: " & Err.Description
        Err.Clear
        On Error GoTo Falha
        If erroArquivo = "" And aplicar Then
            If wb.ReadOnly Then erroArquivo = "Planilha em uso ou somente leitura; nada gravado."
        End If
        If erroArquivo = "" Then
            ' 1a passagem: confere todas as linhas desta planilha antes de gravar qualquer celula
            For Each idx In porArquivo(caminho)
                falhaConf = Conferir(wb, cmd, CLng(idx))
                If falhaConf <> "" Then
                    res(idx, R_MSG) = falhaConf
                    If erroArquivo = "" Then erroArquivo = "Conferencia falhou em " & cmd(idx, C_ABA) & "!" & cmd(idx, C_CEL) & "; nada gravado nesta planilha."
                End If
            Next idx
        End If
        If erroArquivo = "" Then
            For Each idx In porArquivo(caminho)
                Set ws = wb.Worksheets(cmd(idx, C_ABA))
                res(idx, R_ANTERIOR) = NumTexto(ws.Range(cmd(idx, C_CEL)).Value)
                If aplicar Then
                    ws.Range(cmd(idx, C_CEL)).Value = Val(cmd(idx, C_VALOR))
                    res(idx, R_STATUS) = "GRAVADO"
                    gravou = True
                Else
                    res(idx, R_RELIDO) = res(idx, R_ANTERIOR)
                    res(idx, R_STATUS) = "SIMULADO"
                End If
            Next idx
            If gravou Then wb.Save
        End If
        If Not wb Is Nothing Then wb.Close SaveChanges:=False
        Set wb = Nothing

        If erroArquivo <> "" Then
            For Each idx In porArquivo(caminho)
                res(idx, R_STATUS) = "ERRO"
                If res(idx, R_MSG) = "" Then res(idx, R_MSG) = erroArquivo
            Next idx
        ElseIf gravou Then
            ' Releitura em uma abertura nova, somente leitura
            Set wb = Workbooks.Open(Filename:=CStr(efetivo(caminho)), UpdateLinks:=0, ReadOnly:=True)
            For Each idx In porArquivo(caminho)
                Set ws = wb.Worksheets(cmd(idx, C_ABA))
                res(idx, R_RELIDO) = NumTexto(ws.Range(cmd(idx, C_CEL)).Value)
                If Igual(ws.Range(cmd(idx, C_CEL)).Value, Val(cmd(idx, C_VALOR))) Then
                    res(idx, R_STATUS) = "OK"
                Else
                    res(idx, R_STATUS) = "DIVERGENTE"
                    res(idx, R_MSG) = "Valor relido diferente do comando."
                End If
            Next idx
            wb.Close SaveChanges:=False
            Set wb = Nothing
        End If
    Next caminho

    manifestoPath = GravarManifesto(CStr(arquivo), cmd, res, n, modo, efetivo)
    RestaurarAplicacao calcAnterior
    txtResumo = ResumoTexto(res, n)
    MsgBox Choose(modo + 1, "SIMULACAO CONCLUIDA (nada foi gravado)", "APLICACAO CONCLUIDA", _
                  "TESTE EM COPIA CONCLUIDO (planilhas oficiais intactas)") & vbCrLf & vbCrLf & txtResumo & vbCrLf & vbCrLf & _
           "Manifesto:" & vbCrLf & manifestoPath & vbCrLf & vbCrLf & _
           Choose(modo + 1, "Corrija os ERROS antes de aplicar.", "Envie o manifesto no QAPP (Registrar manifesto).", _
                  "Confira as copias. Este manifesto NAO publica o mes no QAPP."), _
           vbInformation, "IDF QAPP"
    Exit Sub

Falha:
    msgFalha = Err.Description
    On Error Resume Next
    If Not wb Is Nothing Then wb.Close SaveChanges:=False
    RestaurarAplicacao calcAnterior
    MsgBox "EXECUCAO INTERROMPIDA." & vbCrLf & vbCrLf & msgFalha, vbCritical, "IDF QAPP"
End Sub

Private Function Conferir(ByVal wb As Workbook, ByRef cmd() As String, ByVal i As Long) As String
    Dim ws As Worksheet, partes() As String, ref() As String, esperado As String, atual As String
    If Not ExisteAba(wb, cmd(i, C_ABA)) Then
        Conferir = "Aba " & cmd(i, C_ABA) & " nao encontrada."
        Exit Function
    End If
    If Not IsNumeric(Replace(cmd(i, C_VALOR), ".", Application.International(xlDecimalSeparator))) Then
        Conferir = "Valor invalido no comando: " & cmd(i, C_VALOR)
        Exit Function
    End If
    ' Verificacao no formato ABA!CELULA=TEXTO (cabecalho do mes na planilha)
    partes = Split(cmd(i, C_VERIF), "=")
    If UBound(partes) <> 1 Then
        Conferir = "Verificacao invalida: " & cmd(i, C_VERIF)
        Exit Function
    End If
    ref = Split(partes(0), "!")
    If UBound(ref) <> 1 Then
        Conferir = "Verificacao invalida: " & cmd(i, C_VERIF)
        Exit Function
    End If
    If Not ExisteAba(wb, ref(0)) Then
        Conferir = "Aba de verificacao " & ref(0) & " nao encontrada."
        Exit Function
    End If
    Set ws = wb.Worksheets(ref(0))
    esperado = UCase(Trim(partes(1)))
    atual = UCase(Trim(CStr(ws.Range(ref(1)).Text)))
    If atual <> esperado Then
        Conferir = "Cabecalho " & partes(0) & " = '" & atual & "', esperado '" & esperado & "' (layout diferente)."
        Exit Function
    End If
    If wb.Worksheets(cmd(i, C_ABA)).Range(cmd(i, C_CEL)).HasFormula Then
        Conferir = "Celula contem formula; nao sera sobrescrita."
        Exit Function
    End If
    Conferir = ""
End Function

Private Function ExisteAba(ByVal wb As Workbook, ByVal nome As String) As Boolean
    Dim ws As Worksheet
    For Each ws In wb.Worksheets
        If StrComp(ws.Name, nome, vbTextCompare) = 0 Then
            ExisteAba = True
            Exit Function
        End If
    Next ws
End Function

Private Function Igual(ByVal atual As Variant, ByVal esperado As Double) As Boolean
    Dim tol As Double
    If IsEmpty(atual) Then Exit Function
    If Not IsNumeric(atual) Then Exit Function
    tol = 0.000000001
    If Abs(esperado) > 1 Then tol = tol * Abs(esperado)
    Igual = (Abs(CDbl(atual) - esperado) <= tol)
End Function

Private Function NumTexto(ByVal v As Variant) As String
    ' Numeros com ponto decimal (Str ignora a configuracao regional); vazio continua vazio.
    If IsEmpty(v) Then
        NumTexto = ""
    ElseIf VarType(v) = vbDouble Or VarType(v) = vbLong Or VarType(v) = vbInteger Or VarType(v) = vbCurrency Or VarType(v) = vbSingle Then
        NumTexto = Trim(Str(v))
    Else
        NumTexto = CStr(v)
    End If
End Function

Private Sub CriarSnapshot(ByVal fso As Object, ByVal comando As String, ByVal porArquivo As Object, _
                          ByVal ano As String, ByVal mes As String, ByVal versao As String)
    Dim raiz As String, destino As String, caminho As Variant, copiados As Long
    raiz = PASTA_HIST & ano & "\" & Format(CLng(mes), "00") & "_QAPP\" & _
           Format(Now, "yyyy-mm-dd_hh-nn-ss") & "_v" & versao & "_ANTES_GRAVACAO\"
    CriarPastas fso, raiz & "PLANILHAS_IDF\"
    For Each caminho In porArquivo.Keys
        destino = raiz & "PLANILHAS_IDF\" & fso.GetFileName(caminho)
        fso.CopyFile CStr(caminho), destino, True
        If Not fso.FileExists(destino) Then Err.Raise vbObjectError + 20, , "Snapshot falhou: " & caminho
        copiados = copiados + 1
    Next caminho
    fso.CopyFile comando, raiz & fso.GetFileName(comando), True
    If copiados <> porArquivo.Count Then Err.Raise vbObjectError + 21, , "Snapshot incompleto; nada foi gravado."
End Sub

Private Sub CriarPastas(ByVal fso As Object, ByVal caminho As String)
    Dim pai As String
    If fso.FolderExists(caminho) Then Exit Sub
    pai = fso.GetParentFolderName(caminho)
    If Len(pai) > 0 Then
        If Not fso.FolderExists(pai) Then CriarPastas fso, pai
    End If
    fso.CreateFolder caminho
End Sub

Private Sub RestaurarAplicacao(ByVal calc As Long)
    On Error Resume Next
    Application.ScreenUpdating = True
    Application.DisplayAlerts = True
    Application.AskToUpdateLinks = True
    Application.EnableEvents = True
    If calc <> 0 Then Application.Calculation = calc
End Sub

Private Function ResumoTexto(ByRef res() As String, ByVal n As Long) As String
    Dim i As Long, ok As Long, sim As Long, erro As Long, divergente As Long
    For i = 1 To n
        Select Case res(i, R_STATUS)
            Case "OK": ok = ok + 1
            Case "SIMULADO": sim = sim + 1
            Case "DIVERGENTE": divergente = divergente + 1
            Case Else: erro = erro + 1
        End Select
    Next i
    ResumoTexto = "OK: " & ok & vbCrLf & "SIMULADO: " & sim & vbCrLf & "DIVERGENTE: " & divergente & vbCrLf & "ERRO: " & erro
End Function

' ------------------------------------------------------------------------------------- leitura / escrita

Private Function LerComando(ByVal caminho As String, ByRef cmd() As String) As Long
    Dim texto As String, linhas() As String, campos As Variant, i As Long, j As Long, n As Long
    texto = LerUtf8(caminho)
    If Len(texto) > 0 Then
        If AscW(Left(texto, 1)) = &HFEFF Then texto = Mid(texto, 2)
    End If
    linhas = Split(Replace(texto, vbCr, ""), vbLf)
    If Join(ParseCsv(linhas(0)), ";") <> COLUNAS Then
        Err.Raise vbObjectError + 1, , "Arquivo nao e um comando IDF QAPP." & vbCrLf & "Cabecalho esperado: " & COLUNAS
    End If
    For i = 1 To UBound(linhas)
        If Len(Trim(linhas(i))) > 0 Then n = n + 1
    Next i
    If n = 0 Then Err.Raise vbObjectError + 10, , "Comando sem linhas."
    ReDim cmd(1 To n, 0 To N_COLUNAS - 1)
    n = 0
    For i = 1 To UBound(linhas)
        If Len(Trim(linhas(i))) > 0 Then
            campos = ParseCsv(linhas(i))
            If UBound(campos) <> N_COLUNAS - 1 Then Err.Raise vbObjectError + 2, , "Linha " & (i + 1) & " com numero de colunas errado."
            n = n + 1
            For j = 0 To N_COLUNAS - 1
                cmd(n, j) = campos(j)
            Next j
        End If
    Next i
    LerComando = n
End Function

Private Function ParseCsv(ByVal linha As String) As String()
    Dim out() As String, n As Long, i As Long, ch As String, campo As String, aspas As Boolean
    ReDim out(0 To 0)
    i = 1
    Do While i <= Len(linha)
        ch = Mid(linha, i, 1)
        If aspas Then
            If ch = """" Then
                If Mid(linha, i + 1, 1) = """" Then
                    campo = campo & """"
                    i = i + 1
                Else
                    aspas = False
                End If
            Else
                campo = campo & ch
            End If
        ElseIf ch = """" Then
            aspas = True
        ElseIf ch = ";" Then
            out(n) = campo
            campo = ""
            n = n + 1
            ReDim Preserve out(0 To n)
        Else
            campo = campo & ch
        End If
        i = i + 1
    Loop
    out(n) = campo
    ParseCsv = out
End Function

Private Function LerUtf8(ByVal caminho As String) As String
    Dim st As Object
    Set st = CreateObject("ADODB.Stream")
    st.Type = 2
    st.Charset = "utf-8"
    st.Open
    st.LoadFromFile caminho
    LerUtf8 = st.ReadText
    st.Close
End Function

Private Function Q(ByVal s As String) As String
    Q = """" & Replace(s, """", """""") & """"
End Function

Private Function GravarManifesto(ByVal comando As String, ByRef cmd() As String, ByRef res() As String, _
                                 ByVal n As Long, ByVal modo As Long, ByVal efetivo As Object) As String
    Dim st As Object, caminho As String, i As Long
    caminho = Left(comando, InStrRev(comando, ".") - 1) & "_MANIFESTO_" & Choose(modo + 1, "SIMULACAO", "APLICACAO", "TESTE_COPIA") & "_" & _
              Format(Now, "yyyymmdd_hhnnss") & ".csv"
    Set st = CreateObject("ADODB.Stream")
    st.Type = 2
    st.Charset = "utf-8"
    st.Open
    st.WriteText """" & Replace(MANIFESTO, ";", """;""") & """" & vbCrLf
    For i = 1 To n
        st.WriteText Q(cmd(i, C_ANO)) & ";" & Q(cmd(i, C_MES)) & ";" & Q(cmd(i, C_VERSAO)) & ";" & Q(cmd(i, C_FORN)) & ";" & _
                     Q(cmd(i, C_PLAN)) & ";" & Q(CStr(efetivo(cmd(i, C_CAMINHO)))) & ";" & Q(cmd(i, C_ABA)) & ";" & Q(cmd(i, C_CEL)) & ";" & Q(res(i, R_ANTERIOR)) & ";" & _
                     Q(cmd(i, C_VALOR)) & ";" & Q(res(i, R_RELIDO)) & ";" & Q(res(i, R_STATUS)) & ";" & Q(res(i, R_MSG)) & vbCrLf
    Next i
    st.SaveToFile caminho, 2
    st.Close
    GravarManifesto = caminho
End Function
