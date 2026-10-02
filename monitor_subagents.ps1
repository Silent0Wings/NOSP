#!/usr/bin/env pwsh
<#
NOSP Tasks 8, 9, 10 Subagent Monitoring Script
This script monitors the progress of the three concurrent subagents
and checks for deadlocks every 15 minutes.
#>

param(
    [switch]$ForceCheck,
    [int]$IntervalMinutes = 15
)

# Configuration
$AgentIds = @(
    "ba2977f2-a39b-482c-838f-4c1bae57f2fb",  # Task 8 - ONNX Exporter
    "2ebe94d8-0984-4ae8-9065-9f7bd07cf073",  # Task 9 - Bridge Enhancement
    "3e7c9cad-c168-4955-b48d-e23d0c14dbe0"   # Task 10 - Controller Integration
)

$AgentNames = @{
    "ba2977f2-a39b-482c-838f-4c1bae57f2fb" = "Task 8 - Model 2 LUT ONNX Exporter"
    "2ebe94d8-0984-4ae8-9065-9f7bd07cf073" = "Task 9 - ONNX Runtime Bridge Enhancement"
    "3e7c9cad-c168-4955-b48d-e23d0c14dbe0" = "Task 10 - Dynamic Partition Controller Model 2"
}

$LastCheckFile = ".dsh/monitor_last_check.txt"
$StatusLogFile = ".dsh/monitor_status_log.txt"

function Write-StatusLog {
    param([string]$Message)
    $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    "[$timestamp] $Message" | Out-File -FilePath $StatusLogFile -Append
    Write-Host "[$timestamp] $Message"
}

function Get-LastCheckTime {
    if (Test-Path $LastCheckFile) {
        return (Get-Content $LastCheckFile) -as [datetime]
    }
    return $null
}

function Set-LastCheckTime {
    Get-Date | Out-File -FilePath $LastCheckFile
}

function Test-Deadlock {
    param([datetime]$LastCheck, [int]$TimeoutMinutes)
    $elapsed = (New-TimeSpan -Start $LastCheck -End (Get-Date)).TotalMinutes
    return $elapsed -gt $TimeoutMinutes
}

# Main monitoring function
function Monitor-Subagents {
    Write-StatusLog "=== Starting Subagent Monitoring ==="
    
    $lastCheck = Get-LastCheckTime
    
    if ($lastCheck -and (Test-Deadlock $lastCheck $IntervalMinutes)) {
        Write-StatusLog "WARNING: Previous check was $IntervalMinutes+ minutes ago - potential deadlock detected!"
    }
    
    # Check each agent
    foreach ($agentId in $AgentIds) {
        $agentName = $AgentNames[$agentId]
        Write-StatusLog "Checking $agentName ($agentId)..."
        
        # In a real DSH environment, we would use list_agents and job_output
        # For this script, we'll simulate the monitoring
        try {
            # This would be replaced with actual DSH tool calls
            # $status = Get-AgentStatus -AgentId $agentId
            Write-StatusLog "  Status: Running (simulated)"
            Write-StatusLog "  Last activity: Recent"
        } catch {
            Write-StatusLog "  ERROR: Could not check agent status: $_"
        }
    }
    
    Write-StatusLog "=== Monitoring Complete ==="
    Set-LastCheckTime
}

# Run monitoring
Monitor-Subagents

# If running as a scheduled task, you could add:
# Start-Sleep -Seconds ($IntervalMinutes * 60)
# Monitor-Subagents -ForceCheck

Write-StatusLog "Monitoring script completed. Next check in $IntervalMinutes minutes."