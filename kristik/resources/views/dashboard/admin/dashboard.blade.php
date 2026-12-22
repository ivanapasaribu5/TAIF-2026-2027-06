@extends('master')

@section('title')
  <title>DiTenun WebApp - Admin Dashboard</title>
@endsection

@section('content')
@if (session('token'))
    <input id="token" type="hidden" data-token={{ session('token') }}>
@endif
<div class="d-flex">
  @include('layout.sidebar')
  
  <div id="page-wrapper" class="gray-bg">
    @include('layout.nav')
    <div class="row wrapper border-bottom white-bg page-heading">
        <div class="col-lg-9">
            <h2>Admin Dashboard</h2>
            <ol class="breadcrumb">
            <li class="breadcrumb-item">
                <a href="{{ route('admin.index') }}">Admin Dashboard</a>
            </li>
            <li class="breadcrumb-item active">
                <strong>Admin Dashboard</strong>
            </li>
            </ol>
        </div>
    </div>
    <div class="wrapper wrapper-content animated fadeInRight">
      <div class="row justify-content-center">

      </div>
    </div>
  </div>
</div>
@endsection